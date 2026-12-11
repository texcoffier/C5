#!/usr/bin/python3
"""
Simple web server with session management
"""

from typing import Dict, List, Tuple, Any, Optional, Union, Callable, Coroutine, Set
import os
import sys
import time
import json
import collections
import tempfile
import zipfile
import asyncio
import logging
import re
import traceback
import html
import io
import pathlib
import glob
import csv
import copy
import signal
from aiohttp import web, WSMsgType
from aiohttp.web_request import Request
from aiohttp.web_response import Response,StreamResponse

from aiohttp.abc import AbstractAccessLogger
import options
import common
import xxx_local
import utilities
from utilities import Session, CourseConfig, JournalLink

# To make casauth work we should not use a proxy
for varname in ('http_proxy', 'https_proxy'):
    if varname in os.environ:
        del os.environ[varname]

Type = int # 0...3 type of source
Answer = Tuple[str, Type, int, str]
AnswerPerType = List[Optional[Answer]] # Only 4 items
Answers = Dict[int,List[Answer]]
Blurs = Dict[int,int]

COMPILERS = [i[8:-3].upper()
             for i in os.listdir('.')
             if i.startswith('compile_')
             and i.endswith('.py')
             and i != 'compile_server.py'
             ]

MAKEFILE_README = """
Le répertoire contient un fichier 'Makefile' définissant le projet.
Lancer les commandes :
    make # Pour compiler toutes les questions
    make 01 # Pour compiler (si c'est nécessaire) et exécuter la question 1
"""

DEFAULT_COURSE_OPTIONS_DICT = {
    line[0]: (line[1], line[2])
    for line in options.DEFAULT_COURSE_OPTIONS
    if len(line) == 3
}

def answer(content:Union[str,bytes], content_type:str="text/html",
           charset:str='utf-8', cache:bool=False) -> Response:
    """Standard response"""
    headers = {
            "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Embedder-Policy": "require-corp",
        }
    if cache and len(content) > 600000:
        headers['Cache-Control'] = 'max-age=86400'
    else:
        headers['Cache-Control'] = 'no-store'
    return web.Response(
        body=content,
        content_type=content_type,
        charset=charset,
        headers=headers
    )

class File:
    """Manage file answer"""
    file_cache:Dict[str,"File"] = {}
    cache = False

    def __init__(self, filename:str):
        self.filename = filename
        self.mtime = 0.
        self.content:Union[str,bytes] = ''
        if '/.' in filename:
            raise ValueError('Hacker')
        self.charset:Optional[str] = 'utf-8'
        if filename.endswith('.html'):
            self.mime = 'text/html'
        elif filename.endswith('.js'):
            self.mime = 'application/x-javascript'
        elif filename.endswith('.mjs'):
            self.mime = 'application/x-javascript'
        elif filename.endswith('.wasm'):
            self.mime = 'application/wasm'
            self.charset = None
        elif filename.endswith('.json'):
            self.mime = 'application/json'
        elif filename.endswith('.zip'):
            self.mime = 'application/zip'
            self.charset = 'binary'
        elif filename.endswith('.ico'):
            self.mime = 'image/vnd.microsoft.icon'
            self.charset = 'binary'
        elif filename.endswith('.css'):
            self.mime = 'text/css'
        elif filename.endswith('.png'):
            self.mime = 'image/png'
            self.charset = 'binary'
        elif filename.endswith('.gif'):
            self.mime = 'image/gif'
            self.charset = 'binary'
        elif filename.endswith('.txt'):
            self.mime = 'text/plain'
            self.charset = 'binary'
        elif filename.endswith('.whl'):
            self.mime = 'application/octet-stream'
            self.charset = 'binary'
        else:
            log(f'Unknown mimetype {filename}')
            self.mime = 'text/plain'
    def get_content(self) -> Union[str,bytes]:
        """Check file date and returns content"""
        mtime = os.path.getmtime(self.filename)
        if mtime != self.mtime:
            self.mtime = mtime
            with open(self.filename, "rb") as file:
                content = file.read()
                self.cache = 'COMPILE_' not in self.filename
                if self.charset not in (None, 'binary'):
                    self.content = content.decode(self.charset)
                else:
                    self.content = content
        return self.content
    def answer(self, content:str='') -> Response:
        """Get the response to send"""
        return answer(
            content or self.get_content(),
            content_type=self.mime,
            charset=self.charset,
            cache=self.cache
        )
    @classmethod
    def get(cls, filename:str) -> "File":
        """Get or create File object"""
        if filename not in cls.file_cache:
            if not os.path.exists(filename):
                if filename.endswith(('.png', '.jpg', '.gif')):
                    return File.get('badname.png')
                raise web.HTTPUnauthorized(body="Arrêtez de hacker! " + filename)
            cls.file_cache[filename] = File(filename)
        return cls.file_cache[filename]

def filter_last_answer(answers:List[Answer]) -> AnswerPerType:
    """Return the last answer of each status"""
    last:AnswerPerType = [None, None, None, None]
    for source_answer_time in answers:
        last[source_answer_time[1]] = source_answer_time
    return last

async def editor(session:Session, is_admin:bool, course:CourseConfig, # pylint: disable=too-many-arguments,too-many-locals
                 login:str, grading:bool=False, feedback:int=0, version:str='') -> Response:
    """Return the editor page.

    If the login contains ':' then it is to edit a session configuration file
    aas: PYTHON=editor:questions.py
    in the case REAL_COURSE=REMOTE=session1:questions.py
    """
    stop = 8000000000
    real_course = course.course
    if ':' in login and is_admin:
        # PYTHON=editor:questions.py → COMPILE_PYTHON/editor
        course = CourseConfig.get(f'COMPILE_{login.split(":")[0].replace("=", "/")}')
        real_course += ':' + login.split(":")[1]
        login = session.login
    else:
        stop = course.stop_timestamp
    infos = await utilities.LDAP.infos(login)
    if grading or feedback >= 5:
        notation = f"NOTATION = {json.dumps(course.get_notation(login))};"
        title = infos['sn'].upper() + ' ' + infos['fn'].title()
    else:
        notation = 'NOTATION = "";'
        title = course.course.split('=', 1)[1]
    if ':' in real_course:
        title = real_course.split(':')[1]

    grades = None
    the_grade = None
    active_teacher_room = course.active_teacher_room.get(login, None)
    if feedback >= 3:
        if feedback >= 4:
            if active_teacher_room:
                the_grade = active_teacher_room.grade
                if feedback >= 5:
                    grades = course.get_grades(login)
            else:
                the_grade = 0
                grades = []
    if not active_teacher_room:
        active_teacher_room = utilities.DEFAULT_STATE
    if not grading:
        active_teacher_room = active_teacher_room[:12] # Remove remarks

    return answer(
        session.header(login=login) + f'''
        <title>{title}</title>
        <link id="theme" rel="stylesheet" href="HIGHLIGHT/{course.theme}.css?ticket={session.ticket}">
        <link rel="stylesheet" href="CSS/ccccc.css?ticket={session.ticket}">
        <script src="HIGHLIGHT/highlight.js?ticket={session.ticket}"></script>
        <script>
            SESSION_LOGIN = "{session.login}";
            GRADING = {int(grading)};{notation}
            STUDENT = "{login}";
            COURSE = "{course.course}";
            REAL_COURSE = "{real_course}";
            SOCK = "wss://{utilities.C5_WEBSOCKET}";
            ADMIN = {int(is_admin)};
            STOP = {stop};
            START = {course.start_timestamp};
            TT = {int(session.login in course.tt_list)};
            INFOS = {json.dumps(infos)};
            WHERE = {json.dumps(active_teacher_room)}
            SERVER_TIME = {time.time()};
            GRADE = {json.dumps(the_grade)};
            GRADES = {json.dumps(grades)};
            COURSE_CONFIG = {json.dumps(course.get_config())};
            COURSE_CONFIG['feedback'] = {feedback};
            COMMENT_STRING = {json.dumps(course.get_language()[1])};
            MEDIA = {json.dumps(course.media)};
            VERSION = {json.dumps(version)};
        </script>
        <script src="JS/ccccc.js?ticket={session.ticket}"></script>''')

def get_login(request, use_match=False):
    if use_match:
        login = request.match_info['login']
    else:
        login = request.query.get('login', '')
    if not utilities.C5_VALIDATE:
        return login # Regression tests use login with uppercase
    login = xxx_local.normalize_login(login)
    if re.match('^[-.\\w]*$', login):
        return login
    raise ValueError(f"Invalid login name: «{login}»")

def handle(base:str='') -> Callable[[Request],Coroutine[Any, Any, Response]]:
    """Send the file content"""
    async def real_handle(request:Request) -> Response: # pylint: disable=too-many-branches,too-many-return-statements
        if base:
            session = None # Not authenticated
        else:
            session = await Session.get_or_fail(request)
            login = session.login
        filename = request.match_info['filename']
        course = None
        if not session:
            assert '/.' not in filename
            assert base
            filename = base + '/' + filename
        else:
            if '=' in filename:
                course = CourseConfig.get(utilities.get_course(filename.lstrip('=')))
                if not course:
                    log(f'Invalid session {login} {filename}')
                    return answer('Session inconnue')
                if not course.dir_log:
                    return session.message('unknown')
                is_admin = session.is_grader(course)
                if session.is_student() and not is_admin:
                    login_as = ''
                    status = course.status(login, session.hostname)
                else:
                    login_as = get_login(request)
                    if login_as == login:
                        login_as = ''
                    if login_as and session.is_proctor(course):
                        status = course.status(login_as) # Should not modify anything
                    else:
                        status = course.status(login, session.hostname)
                # print('session=', session.login, "is_student=", session.is_student(),
                #       "is_admin=", is_admin, utilities.CONFIG.is_admin(session.login),
                #       "status=", status, "login_as=", login_as)
                if status == 'draft':
                    return session.message('draft')
                feedback = course.get_feedback(login_as or login)
                if not is_admin:
                    if status == 'done' and not feedback:
                        await course.auto_close()
                        return session.message('done')
                    if status == 'pending':
                        return session.message('pending', course.start_timestamp)
                    if status == 'checkpoint':
                        return session.message('checkpoint')
            if filename.startswith("="):
                version = request.match_info.get('version', '')
                if version:
                    place = course.active_teacher_room[login][2]
                    changed = place.split(',')
                    if len(changed) <= 3:
                        changed = ['?', '0', '0', version]
                    else:
                        changed[3] = version
                    course.active_teacher_room[login][2] = ','.join(changed)
                    feedback = 0 # No feedback on try
                if course.running(login, session.hostname) or course.get_feedback(login):
                    return await editor(session, is_admin, course, login_as or login, feedback=feedback, version=version)
                log(f'INVALID session {login} {filename}')
                return answer('Session inconnue')
            if '=' in filename:
                feedback = course.get_feedback(login)
                if not course.running(login, session.hostname) and not feedback:
                    log(f'Invalid SESSION {login} {filename}')
                    return answer('Session inconnue')

                filename = course.file_js[:-3] + '+'
                if feedback >= 5 or is_admin:
                    filename += 'ANSWER+GRADING'
                filename += '.js'
        return File.get(filename).answer()
    return real_handle

async def grade(request:Request) -> Response:
    """Display the grading page"""
    session, course = await get_teacher_login_and_course(request)
    is_grader = session.is_grader(course)
    if not is_grader:
        return answer("Vous n'êtes pas autorisé à noter.")
    return await editor(session, True, course, get_login(request, use_match=True), grading=True)

async def grading(request:Request) -> Response:
    """Display the grading page"""
    session, course = await get_teacher_login_and_course(request)
    is_grader = session.is_grader(course)
    if not is_grader:
        return answer("Vous n'êtes pas autorisé à noter.")
    return answer(session.header() +
        f'''
        <link rel="stylesheet" href="CSS/grading.css?ticket={session.ticket}">
        <script>
        STUDENTS = {json.dumps(await course.get_students())};
        COURSE = {json.dumps(course.course)};
        TICKET = {json.dumps(session.ticket)};
        GRADING = {json.dumps(course.state == 'Grade')};
        </script>
        <script src="JS/grading.js?ticket={session.ticket}"></script>
        <title>GRADING {course.course}</title>
        ''')

async def record_grade(request:Request) -> Response:
    """Log a grade"""
    session, course = await get_teacher_login_and_course(request)
    is_grader = session.is_grader(course)
    if not is_grader:
        return answer("ccccc.record_not_done(\"Vous n'êtes pas autorisé à noter.\")")
    post = await request.post()
    login = str(post['student'])
    if not os.path.exists(f'{course.dir_log}/{login}'):
        return answer("ccccc.record_not_done(\"Aucun travail à noter.\")")
    if 'grade' in post:
        if post.get('auto_grading', 0):
            teacher_login = '*' + session.login
        else:
            teacher_login = session.login
        grades = course.append_grade(
            login, [int(time.time()), teacher_login, post['grade'], post['value']])
        course.doing_grading[session.login] = time.time()
    else:
        grades = course.get_grades(login)
    return answer(f"ccccc.update_grading({json.dumps(grades)})")

async def load_student_infos() -> None:
    """Load all student info in order to answer quickly"""
    start = time.time()
    try:
        for config in CourseConfig.load_all_configs():
            pass
            # No need to update login information
            # for old sessions.
            # for login in config.active_teacher_room:
            #     await utilities.LDAP.infos(login)
    except: # pylint: disable=bare-except
        log(traceback.format_exc())
    log(f'Load all sessions time: {time.time() - start}')

    while True:
        for config in CourseConfig.load_all_configs():
            if config.file_config_need_update:
                log(f'Update {config.file_config} for fast startup')
                config.create_file_config()
                await asyncio.sleep(0.1)
        await asyncio.sleep(3600)

async def simulate_active_student() -> None:
    """Send a student activity to checkpoints page every seconds"""
    course = CourseConfig.get('COMPILE_REMOTE/grapic')
    student = next(iter(course.active_teacher_room))
    while True:
        await asyncio.sleep(1)
        course.to_send.append(('active_teacher_room', 3, student, time.time()))
        if not course.send_journal_running:
            course.send_journal_running = True
            asyncio.ensure_future(course.send_journal())

async def startup(app:web.Application) -> None:
    """For student names and computer names"""
    app['load_student_infos'] = asyncio.create_task(load_student_infos())
    # app['simulate_active_student'] = asyncio.create_task(simulate_active_student())
    log("DATE HOUR STATUS TIME METHOD(POST/GET) TICKET/URL")
    def close_all(*_args, **_kargs):
        JournalLink.close_all_sockets()
    signal.signal(signal.SIGTERM, close_all)


async def get_author_login(request:Request) -> Session:
    """Get the admin login or redirect to home page if it isn't one"""
    session = await Session.get_or_fail(request)
    if not session.is_author():
        raise session.exception('not_author')
    return session

async def get_admin_login(request:Request) -> Session:
    """Get the admin login or redirect to home page if it isn't one"""
    session = await Session.get_or_fail(request)
    if not session.is_admin():
        raise session.exception('not_admin')
    return session

async def get_root_login(request:Request) -> Session:
    """Get the root login or redirect to home page if it isn't one"""
    session = await Session.get_or_fail(request)
    if not session.is_root():
        raise session.exception('not_root')
    return session

async def get_teacher_login_and_course(request:Request, allow=None) -> Tuple[Session,CourseConfig]:
    """Get the teacher login or redirect to home page if it isn't one"""
    session = await Session.get_or_fail(request)
    course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    if session.is_student() and allow != session.login and not session.is_proctor(course):
        raise session.exception('not_teacher')
    return session, course

async def adm_course(request:Request) -> Response:
    """Course details page for administrators"""
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        raise session.exception('not_proctor')

    stream = web.StreamResponse(headers={
            "Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Embedder-Policy": "require-corp",
        })
    stream.content_type = 'text/html;charset=UTF-8'
    await stream.prepare(request)
    await stream.write(
        (session.header() + f"""
            <script>
            STUDENT_DICT = {json.dumps(course.active_teacher_room)};
            COURSE = '{course.course}';
            NOTATION = {json.dumps(course.config['notation'])};
            NOTATIONB = {json.dumps(course.config['notationB'])};
            STUDENTS = {{
            """).encode('utf-8'))
    separator = ''
    for user in sorted(os.listdir(course.dir_log)):
        files:List[str] = []
        student:Dict[str,Any] = {'files': files}
        for filename in sorted(os.listdir(f'{course.dir_log}/{user}')):
            if '.' in filename:
                # To not display executables
                files.append(filename)
        try:
            student['status'] = course.status(user)
            with open(f'{course.dir_log}/{user}/journal.log', encoding='utf-8') as file:
                student['journal'] = file.read()

            filename = f'{course.dir_log}/{user}/grades.log'
            if os.path.exists(filename):
                with open(filename, encoding='utf-8') as file:
                    student['grades'] = file.read()
        except IOError:
            pass
        await stream.write(f'{separator} {json.dumps(user)}: {json.dumps(student)}'.encode('utf-8'))
        separator = ','

    await stream.write(
        f"""}}
            </script>
            <script src="JS/adm_course.js?ticket={session.ticket}"></script>
            <div id="top"></div>
            """.encode('utf-8'))
    return stream

async def git_pull(course, stream):
    """GIT pull for a course."""
    await stream.write(f'<h1>{course.course}</h1>'.encode('utf-8'))
    git_url = course.config['git_url']
    if not git_url:
        await stream.write("Vous devez d'abord définir l'URL GIT".encode('utf-8'))
        return
    command = rf'''
    cd {course.dir_session}
    echo "
*.cf
*.js
*.json
*~
.gitignore
LOGS
" >.gitignore
    if [ ! -d .git ]
    then
        git init
        mkdir XXX
        mv questions.py MEDIA XXX 2>/dev/null
        git pull {git_url}
        mv XXX/questions.py .
        if [ -d XXX/MEDIA ]
            then
            mkdir MEDIA 2>/dev/null
            mv XXX/MEDIA/* MEDIA
            rmdir XXX/MEDIA
            fi
        rmdir XXX
        git status # The status should be clean
    else
        git stash
        git pull {git_url}
        git stash pop
        if ! git diff --exit-code --quiet
        then
            echo -n '<div style="background:#FF0">'
            (
            echo "############################# START ###########################"
            echo "patch -u -p1 <<%END-OF_FILE%"
            git diff --binary
            echo "%END-OF_FILE%"
            echo "git add questions.py MEDIA"
            echo "git commit -m 'Modifications venant de C5'"
            echo "git push"
            echo "############################# STOP ###########################"
            ) | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g'
            echo "</div>"
        fi
    fi
    cd ../..
    make {course.dir_session}/questions.js
    '''

    await stream.write(b'<pre>')
    process = await asyncio.create_subprocess_exec(
                'sh', '-c', command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                )
    while True:
        data = await process.stdout.read(64 * 1024)
        if data:
            await stream.write(data)
        else:
            break
    await stream.write(b'</pre>')

async def adm_git_pull(request:Request) -> Response:
    """Course details page for administrators"""
    session, config = await get_course_config(request)
    course = request.match_info['course']
    if course.startswith('^'):
        configs = CourseConfig.courses_matching(course, session)
    else:
        configs = [config]

    stream = web.StreamResponse()
    stream.content_type = 'text/html;charset=UTF-8'
    await stream.prepare(request)
    await stream.write(b'<title>GIT PULL</title>')

    for config in configs:
        if session.is_admin(config):
            await git_pull(config, stream)
    return stream

async def adm_force_grading_done(request:Request) -> Response:
    """Force grading done for complete grading"""
    session, config = await get_course_config(request)
    course = request.match_info['course']
    if course.startswith('^'):
        configs = CourseConfig.courses_matching(course, session)
    else:
        configs = [config]

    stream = web.StreamResponse()
    stream.content_type = 'text/html;charset=UTF-8'
    await stream.prepare(request)
    await stream.write(b'<title>Force grading done</title>')

    for config in configs:
        if not session.is_admin(config):
            continue
        await stream.write(f'<h1>{config.course}</h1><pre>'.encode('utf-8'))
        nbr_grades = {'a': common.Grades(config.notation).nr_grades_and_competences()}
        if config.notationB:
            nbr_grades['b'] = common.Grades(config.notationB).nr_grades_and_competences()
        else:
            nbr_grades['b'] = nbr_grades['a']
        for student, state in config.active_teacher_room.items():
            if state.feedback == 5:
                await stream.write(f'{student}: yet with feedback.\n'.encode('utf-8'))
                continue
            if not state.grade:
                await stream.write(f'{student}: ungraded.\n'.encode('utf-8'))
                continue
            version = state.room.split(',')[3]
            if state.grade[1] != nbr_grades[version]:
                await stream.write(f'{student}: grading unfinished.\n'.encode('utf-8'))
                continue # Not finished grading
            config.set_active_teacher_room(student, 'feedback', 5)
            await stream.write(f'{student}: <b>Force grading done.</b>\n'.encode('utf-8'))
        await stream.write(b'</pre>')
    return stream

def move_to_trash(path, timestamp=None):
    """Move a file to the Trash"""
    path = str(path)
    if os.path.exists(path):
        if timestamp is None:
            timestamp = time.strftime('%Y%m%d%H%M%S')
        if not os.path.exists('Trash'):
            os.mkdir('Trash', 0o700)
        os.rename(path, f'Trash/{timestamp}-{path.replace("/", "_")}')

async def adm_media(request:Request) -> Response:
    """Display session media"""
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        raise session.exception('not_proctor')
    action = request.match_info['action']
    media = request.match_info['media']
    medias = []

    # Create the table of editable media
    with open(course.file_loads, 'r', encoding='utf-8') as file:
        files = json.loads(file.read())
    nbr = 0
    medias.append('''
    <style>
    .media_table { border-spacing: 0px; width: 100% }
    .media_table A { text-decoration: none; vertical-align: top; }
    .media_table TD IFRAME { height:1.2em; width:40em; border: 0px; }
    .media_table TD { white-space: nowrap; }
    .media_table TR.selected TD { background: #FFF }
    .media_table TR.selected TD[rowspan] { background: #EEE }
    #preview { background: #FFF; position: sticky; top: 0px; width: 100%; height: 100vh; }
    .top_src { width: 100% }
    .top_src TD { vertical-align: top }
    .preview { width: 100%; position: relative; }
    </style>
    <script>
    selected = undefined;
    function preview(element, filename) {
        var e = document.getElementById('preview');
        if ( selected )
            selected.className = '';
        e.src = "https://''' + utilities.C5_URL + '/src/' + course.course + '/" + filename + "?ticket=' + session.ticket + '''";
        element.className = "selected";
        selected = element;
    }
    </script>
    <table class="top_src"><tr><td>
    ''')
    def url(path):
        if i in ('QUESTION', 'GRADING'):
            more = '#' + html.escape('{"executor_width":' + str(course.config['positions']['question'][1]) + '}')
        else:
            more = ''
        return f'https://{utilities.C5_URL}/{path}/{course.course}/{name}?ticket={session.ticket}{more}'

    titles = {
        "QUESTION": "HTML source of all the questions and versions",
        "DEFAULT": "Initial contents of the editor",
        "ANSWER": "The expected answers",
        "GRADING": "The grading ladders"
    }

    for i in ('QUESTION', 'DEFAULT', 'ANSWER', 'GRADING'):
        medias.append(f'<b>{titles[i]}</b> :<table class="media_table">')
        for quest, loads in sorted(files.items()):
            if i in loads:
                question = f'<td rowspan="{len(loads[i])}">{quest}'
                for name in loads[i]:
                    medias.append(f'''
                    <tr onmouseenter="preview(this, '{name}')">
                    {question}
                    <td><a target="_blank" href="{url('adm/editor')}">{name}</a>
                    <td><iframe src="{url('media_info')}"></iframe>
                    </tr>''')
                    nbr += 1
                    question = ''
        medias.append('</table>')
    medias.append('<td class="preview"><iframe id="preview"></iframe></tr></table>')
    medias.append('<hr>')

    if nbr == 0:
        medias = []

    medias.append('<button onclick="window.parent.upload_media()">Upload a new media</button>')
    medias.append('<br>')

    for media_name in tuple(course.media):
        if media == media_name:
            if action == 'delete':
                move_to_trash(f'{course.dir_media}/{media_name}')
                course.media.remove(media_name)
                continue
        medias.append(f'''
        <div style="background: #FFF; display: inline-block;">
        {media_name}
        <button onclick="window.location = 'https://{utilities.C5_URL}/adm/media/{course.course}/delete/{media_name}?ticket={session.ticket}'"
                style="float: right; font-family: emoji"
        >🗑</button>
        <br>
        <img src="media/{course.course}/{media_name}?ticket={session.ticket}"
             style="vertical-align: bottom"
        ></div>''')
    return answer(session.header() + ''.join(medias))

def fix_date(value):
    """Parse a date/hour entered by a human"""
    value = re.split('[- :]+', value)
    while len(value) < 6:
        value.append(0)
    value = [int(i or '0') for i in value]
    value = '{:4d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}'.format(*value) # pylint: disable=consider-using-f-string
    try:
        time.strptime(value, '%Y-%m-%d %H:%M:%S')
        return value
    except ValueError:
        return None

async def adm_config_course(config:CourseConfig, action:str, value:str, who:str) -> Union[Response,str]: # pylint: disable=too-many-branches,too-many-statements
    """Configure a course"""
    course = config.course
    if value == 'now':
        value = time.strftime('%Y-%m-%d %H:%M:%S')
    if action == 'stop':
        fixed = fix_date(value)
        if fixed:
            config.set_parameter('stop', fixed, who=who)
            feedback = f"«{course}» Stop date updated to «{fixed}»"
            stop = int(time.mktime(time.strptime(value, '%Y-%m-%d %H:%M:%S')))
            config.autoclose_done = False
            for student in config.active_teacher_room:
                await JournalLink.new(config, student).write(f'#update_stop {stop}')
        else:
            feedback = f"«{course}» Stop date invalid: «{value}»!"
    elif action == 'start':
        fixed = fix_date(value)
        if fixed:
            config.set_parameter('start', fixed, who=who)
            feedback = f"«{course}» Start date updated to «{fixed}»"
        else:
            feedback = f"«{course}» Start date invalid: «{value}»!"
    elif action == 'tt':
        value = xxx_local.normalize_logins(value)
        old_list = set(config.tt_list)
        config.set_parameter('tt', value, who=who)
        feedback = f"«{course}» TT list updated with «{value}»"
        new_list = set(config.tt_list)
        for student in old_list ^ new_list:
            if student in config.active_teacher_room:
                is_tt = student in new_list
                await JournalLink.new(config, student).write(f'#tt {int(is_tt)}')
    elif action == 'expected_students':
        value = xxx_local.normalize_logins(value)
        config.set_parameter('expected_students', value, who=who)
        feedback = f"«{course}» Expected student list updated with «{value}»"
    elif action == 'groups':
        value = xxx_local.normalize_logins(value)
        config.set_parameter('groups', value, who=who)
        feedback = f"«{course}» Group list updated with «{value}»"
    elif action == 'admins':
        value = xxx_local.normalize_logins(value)
        config.set_parameter('admins', value, who=who)
        feedback = f"«{course}» Admins list updated with «{value}»"
    elif action == 'graders':
        value = xxx_local.normalize_logins(value)
        config.set_parameter('graders', value, who=who)
        feedback = f"«{course}» Graders list updated with «{value}»"
    elif action == 'proctors':
        value = xxx_local.normalize_logins(value)
        config.set_parameter('proctors', value, who=who)
        feedback = f"«{course}» Proctors list updated with «{value}»"
    elif action == 'theme':
        if os.path.exists(f'HIGHLIGHT/{value}.css'):
            config.set_parameter('theme', value, who=who)
            feedback = f"«{course}» Highlight theme updated to «{value}»"
        else:
            feedback = f"«{course}» Highlight theme «{value}» does not exists!"
    elif action == 'state':
        if value in ('Draft', 'Ready', 'Grade', 'Done', 'Archive'):
            config.set_parameter('state', value, who=who)
            feedback = f"«{course}» state updated to «{value}»"
        else:
            feedback = f"«{course}» state «{value}» does not exists!"
    elif action == 'allow_copy_paste':
        config.set_parameter('allow_copy_paste', int(value), who=who)
        feedback = f"«{course}» Copy Paste «{'not' if value == '0' else ''} allowed»"
    elif action == 'allow_ip_change':
        config.set_parameter('allow_ip_change', int(value), who=who)
        feedback = f"«{course}» Allow IP change «{'not' if value == '0' else ''} allowed»"
    elif action == 'coloring':
        config.set_parameter('coloring', int(value), who=who)
        feedback = f"«{course}» Syntax coloring: «{value != '0'}»"
    elif action == 'save_unlock':
        config.set_parameter('save_unlock', int(value), who=who)
        yes_no = 'not' if value == '0' else ''
        feedback = f"«{course}» Unlock next question on save «{yes_no} allowed»"
    elif action == 'checkpoint':
        config.set_parameter('checkpoint', int(value), who=who)
        if value == '0':
            feedback = f"«{course}» Automatic access to the session"
        else:
            feedback = f"«{course}» Need teacher approval to start"
    elif action == 'sequential':
        config.set_parameter('sequential', int(value), who=who)
        if value == '0':
            feedback = f"«{course}» All questions are accessible in a random order."
        else:
            feedback = f"«{course}» Questions are accessible only if the previous are corrects."
    elif action == 'notation':
        config.set_parameter('notation', value, who=who)
        feedback = f"«{course}» Notation version A set to {value[:100]}"
    elif action == 'notationB':
        config.set_parameter('notationB', value, who=who)
        feedback = f"«{course}» Notation version B set to {value[:100]}"
    elif action == 'notation_max':
        config.set_parameter('notation_max', float(value), who=who)
        feedback = f"«{course}» Maximum grade set to {value[:100]}"
    elif action == 'highlight':
        assert re.match('^#[0-9A-Z]{3}$', value)
        config.set_parameter('highlight', value, who=who)
        feedback = f"«{course}» The session color is now {value}"
    elif action == 'display_student_filter':
        config.set_parameter('display_student_filter', int(value), who=who)
        feedback = f"«{course}» «{'do not' if value == '0' else ''} display student filter."
    elif action == 'display_session_name':
        config.set_parameter('display_session_name', int(value), who=who)
        feedback = f"«{course}» «{'do not' if value == '0' else ''} display session name."
    elif action == 'display_my_rooms':
        config.set_parameter('display_my_rooms', int(value), who=who)
        feedback = f"«{course}» «{'do not' if value == '0' else ''} display «My rooms»."
    elif action == 'default_building':
        buildings = set(utilities.get_buildings())
        if value in buildings:
            config.set_parameter('default_building', value, who=who)
            feedback = f"«{course}» default building is «{value}»."
        else:
            feedback = f"«{course}» «{value}» not in {buildings}!"
    elif action == 'positions':
        try:
            value = json.loads(value)
        except json.decoder.JSONDecodeError:
            value = None
            feedback = "Invalid JSON for position"
        if value:
            cleaned = {
                key: value.get(key, default_value)
                for key, default_value in DEFAULT_COURSE_OPTIONS_DICT[action][0].items()
            }
            config.set_parameter(action, cleaned, who=who)
            feedback = "Block positions updated"
    elif action in DEFAULT_COURSE_OPTIONS_DICT:
        default_value, _comment = DEFAULT_COURSE_OPTIONS_DICT[action]
        if isinstance(default_value, int):
            if value == 'on':
                value = 1
            value = int(value)
        if isinstance(default_value, float):
            value = float(value)
        elif isinstance(default_value, (list, dict)):
            value = json.loads(value)
        config.set_parameter(action, value, who=who)
        feedback = f"«{course}» {action}={value}"

    return answer(
        f'''<script>window.parent.update_course_config(
            {json.dumps(config.config)}, {json.dumps(feedback)})</script>''')

async def adm_config(request:Request) -> Response: # pylint: disable=too-many-branches
    """Course details page for administrators"""
    action = request.match_info['action']
    try:
        post = await request.post()
        value = post['value']
    except: # pylint: disable=bare-except
        value = request.match_info.get('value')

    session, config = await get_course_config(request)
    course = config.course
    if course.startswith('^'):
        # Configuration of multiple session with regular expression
        the_answers = []
        for conf in CourseConfig.courses_matching(course, session):
            the_answers.append(await adm_config_course(conf, action, value, session.login))
    else:
        # Configuration of a single session
        the_answers = [await adm_config_course(config, action, value, session.login)]
    if the_answers:
        if isinstance(the_answers[0], str):
            return answer('<br>'.join(str(i) for i in the_answers))
        return the_answers[0]
    return answer("Aucune session ne correspond")

async def adm_rename(request:Request) -> Response: # pylint: disable=too-many-branches
    session, config = await get_course_config(request)
    if not session.is_admin(config):
        raise session.exception('not_admin')
    value = request.match_info['new'].strip()
    new_dirname = f'COMPILE_{config.compiler}/{value}'
    if not utilities.good_session_name(value):
        return answer(f"«{value}» invalid name because it contains special characters")
    if os.path.exists(new_dirname):
        return answer(f"«{value}» exists!")
    os.rename(config.dir_session, new_dirname)
    del CourseConfig.configs[config.dir_session] # Delete old
    CourseConfig.get(new_dirname) # Full reload of new (safer than updating)
    return answer(f"«{config.course}» Renamed as «{config.compiler}={value}». Now close this page!")

def text_to_dict(text:str) -> Dict[str,str]:
    """Transform a user text to a dict.
             key1 value1
             key2 value2
        Become: {'key1': 'value1', 'key2': 'value2'}
    """
    dictionary = {}
    for line in text.strip().split('\n'):
        line = line.strip()
        if line:
            try:
                key, value = line.split(' ', 1)
                dictionary[key] = value
            except ValueError:
                pass
    return dictionary

async def adm_c5(request:Request) -> Response: # pylint: disable=too-many-branches,too-many-statements
    """Remove a C5 master"""
    _session = await get_root_login(request)
    action = request.match_info['action']
    post = await request.post()
    value = str(post['value'])
    more = "Nothing to do"
    if action.startswith(('add_', 'del_')):
        deladd, what = action.split('_')
        logins = getattr(utilities.CONFIG, what + 's')
        if deladd == 'add':
            if value not in logins:
                logins.append(value)
        else:
            if value in logins:
                logins.remove(value)
        utilities.CONFIG.set_value(what + 's', logins)
        more = f"{what.title()} {deladd} «{value}»"
    elif action == 'ips_per_room':
        try:
            utilities.CONFIG.set_value_dict(action, text_to_dict(value))
            more = f"IPs per room updated to<pre>{value}</pre>"
        except ValueError:
            more = "Invalid syntax!"
    elif action == 'messages':
        try:
            utilities.CONFIG.set_value_dict(action, text_to_dict(value))
            more = f"Messages updated to<pre>{value}</pre>"
        except ValueError:
            more = "Invalid syntax!"
    elif action == 'ticket_ttl':
        try:
            utilities.CONFIG.set_value(action, int(value))
            more = f"Ticket TTL updated to {value} seconds"
        except ValueError:
            more = "Invalid ticket TTL!"
    elif action == 'student':
        try:
            utilities.CONFIG.set_value(action, value)
            more = f"Student detector updated to «{value}» regexp"
        except ValueError:
            more = "Invalid regexp!"
    elif action == 'eval':
        try:
            result = repr(eval(value)) # pylint: disable=eval-used
        except: # pylint: disable=bare-except
            result = traceback.format_exc()
        more = '<b>' + html.escape(value) + '</b><pre>' + html.escape(result) + '</pre>'
    else:
        more = "You are a hacker!"
    return await adm_root(request, more)

async def adm_root(request:Request, more:str='') -> Response:
    """Home page for roots"""
    if more:
        if more.endswith('!'):
            more = '<div id="more" style="background: #F88">' + more + '</div>'
        else:
            more = '<div id="more">' + more + '</div>'

    session = await get_root_login(request)
    return answer(
        session.header((), more)
        + f'<script src="JS/adm_root.js?ticket={session.ticket}"></script>')

async def adm_restart(request:Request) -> Response:
    """Restart the server"""
    await get_admin_login(request)
    os.execv(sys.executable, [sys.executable] + sys.argv)

async def adm_get(request:Request) -> StreamResponse:
    """Get a file or a ZIP"""
    session = await get_admin_login(request)
    filename = request.match_info['filename']
    if '/.' in filename:
        content = 'Hacker'
    else:
        if filename.endswith('.zip'):
            stream = web.StreamResponse()
            stream.content_type = 'application/zip'
            await stream.prepare(request)
            course = filename[:-4]
            exclude = ['*/' + name + '*'
                       for name in request.match_info.get('exclude', '').split(' ')
                       if name and not name.startswith('-')
                      ]
            if course.startswith('COMPILE_^'):
                course = course.split('COMPILE_')[1]
                courses = [config.dir_session
                           for config in CourseConfig.configs.values()
                           if session.is_admin(config) and re.match(course, config.session)
                           ]
            else:
                courses = [course.replace('=', '/', 1)]
            args = ['zip', '-r', '-', *courses,
                    '--exclude', '*/HOME/*', '*/.git/*', *exclude]
            process = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                )
            assert process.stdout
            data = b'FakeData'
            while data:
                data = await process.stdout.read(64 * 1024)
                await stream.write(data)
            return stream
        with open(filename, 'r', encoding='utf-8') as file:
            content = file.read()
    return answer(content, content_type='text/plain')

async def my_zip(request:Request) -> StreamResponse: # pylint: disable=too-many-locals
    """Get ZIP"""
    session = await Session.get_or_fail(request)
    course = request.match_info['course']
    if course != 'C5.zip':
        configs = [CourseConfig.get(utilities.get_course(course))]
    else:
        configs = list(CourseConfig.configs.values())
    data = io.BytesIO()
    with zipfile.ZipFile(data, mode="w", compression=zipfile.ZIP_DEFLATED) as zipper:
        for config in configs:
            if (config.get_feedback(session.login) == 0
                    and config.checkpoint):
                continue
            journa = config.get_journal(session.login)
            if not journa:
                continue
            makefile = config.get_makefile()
            if makefile:
                zipper.writestr(f'C5/{config.course.replace("=", "_")}/Makefile', makefile)
            for question, stats in journa.questions.items():
                if question < 0:
                    continue
                source = stats.source
                mtime = time.localtime(int(journa.timestamps[stats.head-1]))
                timetuple = (mtime.tm_year, mtime.tm_mon, mtime.tm_mday,
                                mtime.tm_hour, mtime.tm_min, mtime.tm_sec)
                title = config.get_question_path(question)
                zipper.writestr(title, source)
                zipper.infolist()[-1].date_time = timetuple

    stream = web.StreamResponse()
    stream.content_type = 'application/zip'
    await stream.prepare(request)
    await stream.write(data.getvalue())

    return stream

async def my_git(request:Request) -> StreamResponse: # pylint: disable=too-many-locals
    """Create GIT repository"""
    session = await Session.get_or_fail(request)
    course = CourseConfig.get(utilities.get_course(request.match_info['course']))

    answers, _blurs = get_answers(course.dir_log, session.login)
    if not os.path.exists('xxx-GIT'):
        os.mkdir('xxx-GIT')
    root = f'xxx-GIT/{session.login}'
    if not os.path.exists(root):
        os.mkdir(root)
    git_dir = None

    async def run(program, *args, **kargs):
        if 'cwd' not in kargs:
            kargs['cwd'] = git_dir
        process = await asyncio.create_subprocess_exec(program, *args, **kargs)
        await process.wait()

    git_dir = ''
    infos = await utilities.LDAP.infos(session.login)
    author_name = f"{infos['fn'].title()} {infos['sn'].upper()}"
    author_email = infos.get('mail', 'x@y.z')
    question = None
    for (source, _type, timestamp, tag), question in sorted(
            ((source, question) # The saved sources
            for question, sources in answers.items()
            for source in sources
            if source[1] <= 1
            ),
            key = lambda x: x[0][2]):
        question = int(question)
        title = course.get_question_path(question)
        filename = pathlib.Path(root + '/' + title)
        filename.parent.mkdir(parents=True, exist_ok=True)
        filename.write_text(source, encoding='utf8')
        if not git_dir:
            git_dir = str(filename.parent)
            await run('git', 'init', '-b', 'master')
            makefile = course.get_makefile()
            if makefile:
                pathlib.Path(f'{root}/C5/{course.course.replace("=", "_")}/Makefile').write_text(
                    makefile, encoding='utf8')
                await run('git', 'add', 'Makefile')
        await run('git', 'add', course.get_question_filename(question))
        await run(
            'git', 'commit',
            '-m', f'{course.get_question_name(question)}: {tag}',
            '--date', str(timestamp),
            env={
                'GIT_AUTHOR_NAME': author_name,
                'GIT_AUTHOR_EMAIL': author_email,
                'GIT_COMMITTER_NAME': author_name,
                'GIT_COMMITTER_EMAIL': author_email,
             })
    if git_dir:
        await run('git', 'gc')
    else:
        return answer("Rien n'a été trouvé pour mettre dans le dépôt GIT")

    data = io.BytesIO()

    with zipfile.ZipFile(data, mode="w", compression=zipfile.ZIP_DEFLATED) as zipper:
        zipper.writestr('C5/README',
            f'''Dans un shell, mettez-vous dans la session C5 qui vous intéresse :
    cd '{str(filename.parent).replace(root + '/C5/', '')}'
{MAKEFILE_README}
Pour voir l'historique de vos modifications, voici les commandes :
    git log        # Les dates des changements et les TAG que vous avez mis.
    git log --stat # idem + nombre de lignes ajoutées et enlevées.
    git log -p     # Affiche les changements entre une version et la suivante.
    git log -p '{course.get_question_filename(question)}' # Seulement pour le fichier indiqué.

Toutes les commandes précédentes affichent un numéro de commit en hexadécimal.
    git show UnNuméroDeCommit     # affiche les modifications faites à cette date.
    git checkout UnNuméroDeCommit # modifie les fichiers pour revenir à cette date.
    # Affiche le contenu du fichier pour le commit indiqué :
    git show UnNuméroDeCommit:'{course.get_question_filename(question)}'

''')
        for filename in pathlib.Path(root + '/C5').rglob('**/*'):
            zipper.write(filename, arcname=str(filename).replace(root + '/', ''))
    await run('rm', '-rf', root, cwd='.')
    stream = web.StreamResponse()
    stream.content_type = 'application/zip'
    await stream.prepare(request)
    await stream.write(data.getvalue())
    return stream

def get_answers(course:str, user:str, compiled:bool=False) -> Tuple[Answers, Blurs] : # pylint: disable=too-many-branches,too-many-locals
    """Get question answers.
       The types are:
         * 0 : saved source
         * 1 : source passing the test
         * 2 : compilation (if compiled is True)
         * 3 : Final state of the source code
    Returns 'answers' and 'blurs'
    answers is a dict from question to a list of [source, type, timestamp, tag]
    """
    answers:Answers = collections.defaultdict(list)
    blurs:Dict[int,int] = collections.defaultdict(int)
    final:Dict[int,str] = {}
    filename = f'{course}/{user}/journal.log'
    if not os.path.exists(filename):
        return answers, blurs
    journa = common.Journal()
    with open(f'{course}/{user}/journal.log', newline='\n', encoding='utf-8') as file:
        for line in file:
            line = line[:-1]
            if not line:
                continue
            journa.append(line)
            timestamp = int(journa.timestamp)
            final[journa.question] = (journa.content, 3, timestamp, '')
            if line.startswith('Sanswer'):
                answers[journa.question].append((journa.content, 1, timestamp, ''))
            elif line.startswith('Ssave'):
                answers[journa.question].append((journa.content, 0, timestamp, ''))
            elif line.startswith('Ssnapshot'):
                answers[journa.question].append((journa.content, 3, timestamp, ''))
            elif line.startswith('t'):
                answers[journa.question].append((journa.content, 0, timestamp, line[1:-1]))
            elif line.startswith('B'):
                blurs[journa.question] += 1
            elif compiled and line.startswith('c'):
                answers[journa.question].append((journa.content, 2, timestamp, ''))
    # XXX These lines are only useful for journals generated by upgrade_logs.py
    for question, responses in enumerate(answers.values()):
        for response in responses:
            if response[1] == 3:
                break # Yet a snapshot
        else:
            if question in final:
                responses.append(final[question])
    return answers, blurs

def question_source(config:CourseConfig, comment:str, where:str, user:str, # pylint: disable=too-many-arguments,too-many-locals
                    question:int, answers:List[Answer], blurs:Blurs):
    """Nice source content"""
    content = [
        f"""
{comment} ##################################################################
{comment} {config.session}
{comment} {where}
{comment} {f'Nombre de pertes de focus : {blurs[question]}' if blurs[question] else ''}
{comment} {user}     Question {question+1}
{comment} ##################################################################

"""]

    last = filter_last_answer(answers)
    current = 0
    last_source = ''
    for infos, what in zip(last, (
        "sauvegarde manuelle par l'étudiant",
        'test réussi',
        'compilation faites après la sauvegarde manuelle (pouvant ajouter des bugs)',
        'sauvegarde de dernière seconde (aucune sauvegarde ni compilation)')):
        if not infos:
            continue
        source, _what, timestamp, tag = infos
        if timestamp < current:
            continue
        if last_source == source:
            continue
        last_source = source
        current = timestamp
        content.append(f"""
{comment} ------------------------------------------------------------------
{comment} {time.ctime(timestamp)} {tag} : {what}
{comment} ------------------------------------------------------------------

{source}
""")

    return ''.join(content)

async def adm_answers(request:Request) -> StreamResponse: # pylint: disable=too-many-locals
    """Get students answers"""
    _session, config = await get_teacher_login_and_course(request)
    fildes, filename = tempfile.mkstemp()
    extension, comment = config.get_language()[:2]
    students = request.match_info['students']
    if students != '*':
        students = set(students.split(','))
    try:
        with zipfile.ZipFile(os.fdopen(fildes, "wb"), mode="w") as zipper:
            for user in sorted(os.listdir(config.dir_log)):
                if students != '*' and user not in students:
                    continue
                await asyncio.sleep(0)
                answers, blurs = get_answers(config.dir_log, user, compiled=True)
                if not answers:
                    continue
                infos = config.active_teacher_room.get(user)
                building, pos_x, pos_y, version = ((infos.room or '?') + ',?,?,?').split(',')[:4]
                version = version.upper()
                where = f'Surveillant: {infos.teacher}, {building} {pos_x}×{pos_y}, Version: {version}'
                zipper.writestr(
                    f'{config.dir_log}/{user}#answers.{extension}',
                    ''.join(
                        question_source(config, comment, where, user,
                                        question, answers[question], blurs)
                        for question in answers
                    ))
        with open(filename, 'rb') as file:
            data = file.read()
    finally:
        os.unlink(filename)
        del zipper

    return answer(data, content_type='application/zip')

async def update_file(request:Request, session:Session, compiler:str, replace:str):
    """Update questionnary on disc if allowed"""
    # pylint: disable=too-many-return-statements,too-many-branches
    post = await request.post()
    filehandle = post['course']

    if not hasattr(filehandle, 'filename'):
        return "You must select a file!"
    src_filename = getattr(filehandle, 'filename', None)
    if not src_filename:
        return "You must select a file!"
    if src_filename is None:
        return "You forgot to select a course file!"
    if not src_filename.endswith('.py'):
        return "Only «.py» file allowed!"
    if '/' in src_filename:
        return f"«{src_filename}» invalid name: contains «/»!"
    if replace and replace != src_filename:
        return f"«{src_filename}» is not equal to «{replace}»!"
    compiler_py = 'compile_' + compiler.lower() + '.py'
    if not os.path.exists(compiler_py):
        return f"«{src_filename}» use a not defined compiler: «{compiler_py}»!"

    dst_dirname = f'COMPILE_{compiler}/{replace or src_filename}'[:-3]
    if os.path.exists(dst_dirname):
        if not replace:
            return f"«{dst_dirname}» file exists!"
    else:
        os.mkdir(dst_dirname)

    # All seems fine

    assert isinstance(filehandle, web.FileField)

    if os.path.exists(dst_dirname + '/questions.py'):
        os.rename(dst_dirname + '/questions.py', dst_dirname + '/questions.py~')
    with open(dst_dirname + '/questions.py', "wb") as file:
        content = filehandle.file.read()
        if content[-1] != b'\n':
            content += b'\n'
        file.write(content)

    process = await asyncio.create_subprocess_exec(
        "make", dst_dirname + '/questions.js',
        stderr=asyncio.subprocess.PIPE
        )
    outputs = await process.stderr.read()
    if outputs:
        errors = f'<pre style="background:#FAA">{outputs.decode("utf-8")}</pre>'
    else:
        errors = ''
    await process.wait()
    if errors:
        if os.path.exists(dst_dirname + '/questions.py~'):
            os.rename(dst_dirname + '/questions.py~', dst_dirname + '/questions.py')
        else:
            for filename in os.listdir(dst_dirname):
                os.unlink(dst_dirname + '/' + filename)
            os.rmdir(dst_dirname)
        return errors

    if replace:
        return f"«{src_filename}» replace «{dst_dirname}/questions.py» file"

    config = CourseConfig.get(dst_dirname)
    config.set_parameter('creator', session.login)
    config.set_parameter('stop', '2100-01-01 00:00:01')
    config.set_parameter('state', 'Draft')
    config.set_parameter('source_update', f'upload {outputs}', who=session.login)
    return f"Course «{dst_dirname}» added"

async def upload_course(request:Request) -> Response:
    """Add a new course"""
    session = await Session.get_or_fail(request)
    message = ''
    compiler = request.match_info['compiler']
    replace = request.match_info['course']
    if replace == '_new_':
        replace = ''
    if replace:
        course = CourseConfig.get(f'COMPILE_{compiler.upper()}/{replace}')
        if not session.is_admin(course):
            message = "Session change is not allowed!"
        if not utilities.good_session_name(replace):
            message = f"Bad session name: {replace}"
        replace += '.py'
    else:
        course = None
        if not session.is_author():
            message = "Session adding is not allowed!"
    if not message:
        message = await update_file(request, session, compiler, replace)
    if '!' not in message and '<pre' not in message and not replace:
        raise web.HTTPFound(f'https://{utilities.C5_URL}/checkpoint/*?ticket={session.ticket}')
    style = 'background:#FAA;'
    if '!' not in message:
        try:
            # Create session.cf
            course = CourseConfig.get(f'COMPILE_{compiler.upper()}/{replace[:-3]}')
            style = ''
        except ValueError:
            message = "ERROR: Le fichier Python ne contient pas un questionnaire."
    if course:
        course.set_parameter('source_update', f'replace {message}', who=session.login)

    return answer('<style>BODY {margin:0px;font-family:sans-serif;}</style>'
        + '<div style="height:100%;' + style + '">'
        + message + '</div>')

async def store_media(request:Request, course:CourseConfig) -> str:
    """Store a file to allow its use in questionnaries"""
    post = await request.post()
    filehandle = post['course']
    if not hasattr(filehandle, 'filename'):
        return "You must select a file!"
    media_name = getattr(filehandle, 'filename', None)
    if not media_name:
        return "You must select a file!"
    if media_name is None:
        return "You forgot to select a course file!"
    assert isinstance(filehandle, web.FileField)
    if not os.path.exists(course.dir_media):
        os.mkdir(course.dir_media)
    with open(f'{course.dir_media}/{media_name}' , "wb") as file:
        file.write(filehandle.file.read())
    return f"""<tt style="font-size:100%">'&lt;img src="{media_name}"&gt;'</tt> or <tt style="font-size:100%">'&lt;img src="media/{course.course}/{media_name}"&gt;'</tt> from other sessions"""

async def upload_media(request:Request) -> Response:
    """Add a new media"""
    session = await Session.get_or_fail(request)
    message = ''
    compiler = request.match_info['compiler']
    course_name = request.match_info['course']
    course = CourseConfig.get(f'COMPILE_{compiler.upper()}/{course_name}')
    if session.is_admin(course):
        message = await store_media(request, course)
        course.update()
    else:
        message = "Not allowed to add media!"

    if '!' in message:
        style = 'background:#FAA;'
    else:
        style = ''
    return answer('<style>BODY {margin:0px;font-family:sans-serif;}</style>'
        + '<div style="height:100%;' + style + '">'
        + message + '<script>window.parent.select_tab("Media")</script></div>')

async def config_reload(request:Request) -> Response:
    """For regression tests"""
    _session = await Session.get(request)
    utilities.CONFIG.load()
    return answer('done')

def tipped(logins_spaced:str) -> str:
    """The best way to display truncated text"""
    logins = re.split('[ \t\n]+', logins_spaced.strip())
    if not logins:
        return '<td class="names"><div></div>'
    if len(logins) == 1:
        return '<td class="clipped names"><div>' + logins[0] + '</div>'
    return '<td class="tipped names"><div>' + ' '.join(logins) + '</div>'

def nice_duration(seconds):
    """Human readable duration"""
    minutes = int(seconds)//60
    hours = minutes // 60
    days = hours // 24
    weeks = days // 7
    if weeks > 100:
        duration = ''
    elif weeks:
        duration = f'{weeks} weeks'
        if days % 7:
            duration += f'+{days % 7}d'
    elif days:
        duration = f'{days} days'
        if hours % 24:
            duration += f'+{hours % 24}h'
    elif hours:
        duration = f'{hours}h'
        if minutes % 60:
            duration += f'{minutes % 60:02d}'
    else:
        duration = f'{minutes}m'
    return duration


def checkpoint_line(session:Session, course:CourseConfig, content:List[str]) -> None:
    """A line in the checkpoint table"""
    waiting, with_me, _done = course.get_waiting_withme_done(session.login)
    bools = ''
    for attr, letter, tip in (
        # ('coloring', '🎨', 'Syntaxic source code coloring'),
        ('allow_copy_paste', '✂', 'Copy/Paste allowed'),
        ('checkpoint', '🚦', 'Checkpoint required'),
        ('sequential', 'S', 'Sequential question access'),
        ('save_unlock', '🔓', 'Save unlock next question'),
        ('allow_ip_change', 'IP', 'Allow IP change'),
        ('expected_students', '🪪', 'Only expected students'),
    ):
        value = course.config.get(attr, 0)
        if str(value).isdigit():
            value = int(value)
        else:
            value = value.strip()
        if value:
            if attr == 'coloring':
                tip += ' «' + course.theme + '»'
            bools += '<span>' + letter + '<var>' + tip + '</var></span>'

    medias = []
    for media in course.media:
        medias.append(f'<a target="_blank" href="media/{course.course}/{media}'
                      f'?ticket={session.ticket}">{media}</a>')
    medias = ' '.join(medias)
    if session.is_grader(course):
        run = 'Try'
    else:
        run = 'Take'
    my_students = course.groups.get(session.login, ()) or tuple(course.active_teacher_room)
    content.append(f'''
    <tr>
    <td class="clipped course"><div>{course.course.split('=')[1]}</div></td>
    <td><input type="checkbox">
    <td class="clipped compiler"><div>{course.course.split('=')[0].title()}</div>
    <td class="clipped title"><div>{html.escape(course.title)}</div>
    <td><div>{len(course.active_teacher_room) or ''}</div>
    <td><div>{len(waiting) if course.checkpoint else ''}</div>
    <td><div><b>{course.number_of_active_students() or ''}</b></div>
    <td><div>{len(with_me) or ''}</div>
    <td style="white-space: nowrap"><div>{course.start if course.start > "2001" else ""}</div>
    <td style="white-space: nowrap"><div>{course.stop if course.stop < "2100" else ""}</div>
    <td style="white-space: nowrap"><div>{nice_duration(course.stop_timestamp - course.start_timestamp)}</div>
    <td style="white-space: nowrap; background:{course.config['highlight']}"><div>{bools}</div>
    <td><div>{
        f'<a target="_blank" href="adm/session/{course.course}?ticket={session.ticket}">Edit</a>'
        if session.is_admin(course) else ''
    }</div>
    <td><div>{
        f'<a target="_blank" href="={course.course}?ticket={session.ticket}">{run}</a>'
        if course.status('').startswith('running') or session.is_grader(course)
        else ''
    }</div>
    <td><div>{
        f'<a target="_blank" href="checkpoint/{course.course}?ticket={session.ticket}">Place</a>'
        if session.is_proctor(course) else ''
    }</div>
    <td><div>{
        f'<a target="_blank" href="grading/{course.course}/{"/".join(my_students)}?ticket={session.ticket}">Grade</a>'
        if my_students and session.is_grader(course) else ''
    }</div>
    <td class="clipped names"><div>{course.creator}</div>
    {tipped(course.config['admins'])}
    {tipped(course.config['graders'])}
    {tipped(course.config['proctors'])}
    {tipped(medias)}
    </tr>''')

def checkpoint_table(session:Session, courses:List[CourseConfig],
                     test:Callable[[CourseConfig], bool],
                     content:List[str], done:Set[CourseConfig]) -> None:
    """A checkpoint table"""
    for course in courses:
        if test(course):
            if course not in done:
                checkpoint_line(session, course, content)
                done.add(course)

async def checkpoint_list(request:Request) -> Response:
    """Page with all checkpoints"""
    session = await Session.get_or_fail(request)
    titles = '''<tr class="sticky2"></div><th><div>Session</div><th><div>☑</div><th><div>Compiler
        </div><th><div>Title
        </div><th><div>Students</div><th><div>Waiting</div><th><div>Actives</div><th><div>With me
        </div><th><div>Start date</div><th><div>Stop date</div><th><div>Duration</div><th><div>Options</div><th><div>Edit</div><th><div>👁</div><th><div>Wait room
        </div><div><th>Grade</div><th><div>Creator</div><th><div>Admins</div><th><div>Graders</div><th><div>Proctors</div><th><div>Media</tr>'''
    content = [
        session.header(),
        f'''
        <script src="JS/checkpoint_list.js?ticket={session.ticket}"></script>
        <link rel="stylesheet" href="CSS/checkpoint_list.css?ticket={session.ticket}">
        <div id="header"></div>
        <table onclick="column_toggle(event)">''']
    def hide_header():
        if '<th>' in content[-1]:
            content.pop()
            content[-1] = content[-1].replace('<th', '<th style="color:#AAF"')
    def add_header(label):
        hide_header()
        content.append('<tr class="sticky">')
        content.append(f'<th class="header" colspan="{titles.count("th")}">{label}</tr>')
        content.append(titles)
    now = time.time()
    courses = [
        course
        for course in sorted(CourseConfig.configs.values(),
            key=lambda i: i.course.split('=')[::-1])
        if session.is_proctor(course) or course.status('').startswith('running')
        ]
    done:Set[CourseConfig] = set()
    add_header("Drafts")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Draft' and session.is_admin(course),
        content, done)
    add_header("Sessions not yet started")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Ready' and now < course.start_timestamp,
        content, done)
    add_header("Sessions running")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Ready'
                       and course.start_timestamp <= now <= course.stop_timestamp,
        content, done)
    add_header("Sessions finished (to move in «grade» or «done» tables)")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Ready' and now > course.stop_timestamp,
        content, done)
    add_header("Sessions to grade")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Grade' and session.is_grader(course),
        content, done)
    add_header("Sessions done")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Done' and session.is_grader(course),
        content, done)
    add_header("Sessions archived")
    checkpoint_table(session, courses,
        lambda course: course.state == 'Archive' and session.is_admin(course),
        content, done)
    hide_header()
    content.append('</table>')
    if session.is_author():
        content.append("""<script>IS_AUTHOR=true;</script><p>
        <div>Download a Python file to add a new session for the compiler: """)
        for compiler in COMPILERS:
            content.append(f'''
            <form method="POST" enctype="multipart/form-data"
                  action="/upload_course/{compiler}/_new_?ticket={session.ticket}">
            <label>
            <input type="file" name="course" accept="text/x-python"
                   onchange="this.parentNode.parentNode.submit()">
            <span>{compiler}</span>
            </label>
            </form>''')
    if session.is_mapper():
        content.append('<p>Edit building map: ')
        for building in sorted(utilities.get_buildings()):
            content.append(f'''
            <button onclick="window.open(\'adm/building/{building}?ticket={session.ticket}\')"
            >{building}</button>''')
    nr_doing_grading = 0
    now = time.time() - 5 * 60
    for course in courses:
        for _teacher, timestamp in course.doing_grading.items():
            if timestamp > now:
                nr_doing_grading += 1

    content.append(f'</div><script>init_interface({nr_doing_grading});</script>')
    content.append('<p><a href="/checkpoint/MAPS/*">Display building maps with hostnames</a>.')
    if session.is_admin():
        content.append('''
        <p><button style="background:#A00;color:#FFF;border: 3px solid #F00"
        onclick="
            var s = document.createElement('SCRIPT');
            s.src = location.href.replace(/checkpoint.*[?]/, 'adm/restart?');
            document.body.appendChild(s);
            alert('Server restart done, press Enter to reload page');
            location.reload();
            ">Restart C5 server (without confirmation).<br>All the editors reload their pages.</button>
        ''')

    return answer(''.join(content))

async def checkpoint(request:Request) -> Response:
    """Display the map with students waiting checkpoint"""
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        raise session.exception('not_proctor')
    return answer(
        session.header() + f'''
        <script>
        SERVER_TIME = {time.time()};
        COURSE = {json.dumps(course.course)};
        STUDENTS = {json.dumps(await course.get_students())};
        MESSAGES = {json.dumps(course.messages)};
        OPTIONS = {json.dumps(course.config)};
        </script>
        <script src="checkpoint/BUILDINGS?ticket={session.ticket}"></script>
        <script src="JS/checkpoint.js?ticket={session.ticket}"></script>
        <link rel="stylesheet" href="HIGHLIGHT/{course.theme}.css?ticket={session.ticket}">
        <script src="HIGHLIGHT/highlight.js?ticket={session.ticket}"></script>
        ''')

async def checkpoint_hosts(request:Request, real_course="=IPS") -> Response:
    """Display the unexpected IP in rooms"""
    session = await Session.get_or_fail(request)
    if session.is_student():
        raise session.exception('not_teacher')
    buildings = utilities.get_buildings()
    ips:Dict[str,Dict[str,int]] = collections.defaultdict(lambda: collections.defaultdict(int))
    if real_course == "=IPS":
        for course in utilities.CourseConfig.configs.values():
            if not course.checkpoint:
                continue
            await asyncio.sleep(0)
            for infos in course.active_teacher_room.values():
                where = infos.room.split(',')
                if len(where) < 3:
                    continue
                if where[0] in buildings:
                    ips[','.join(where[:3])][infos.hostname] += 1
    return answer(
        session.header() + f'''
        <script>
        COURSE = '{real_course}';
        STUDENTS = [];
        MESSAGES = [];
        OPTIONS = {json.dumps({"default_building": ""})};
        IPS = {json.dumps(ips)};
        SERVER_TIME = {time.time()};
        </script>
        <script src="checkpoint/BUILDINGS?ticket={session.ticket}"></script>
        <script src="JS/checkpoint.js?ticket={session.ticket}"></script>
        ''')

async def checkpoint_maps(request:Request) -> Response:
    """The hostname maps"""
    return await checkpoint_hosts(request, real_course="=MAPS")

async def update_browser_data(course:CourseConfig) -> Response:
    """Send update values"""
    return answer(
        f'''
        STUDENTS = {json.dumps(await course.get_students())};
        MESSAGES = {json.dumps(course.messages)};
        CONFIG.computers = {json.dumps(utilities.CONFIG.computers)};
        ''',
        content_type='application/javascript')

async def checkpoint_student(request:Request) -> Response:
    """Display the students waiting checkpoint"""
    student = request.match_info['student']
    room = request.match_info['room']
    if room == 'STOP':
        # The student is allowed to stop the session
        allow = student
    else:
        allow = None
    session, course = await get_teacher_login_and_course(request, allow=allow)
    if allow is None and not session.is_proctor(course):
        return utilities.js_message('not_proctor')
    seconds = int(time.time())
    old = course.active_teacher_room[student]

    if room == 'STOP':
        if course.active_teacher_room[student].active:
            course.set_active_teacher_room(student, 'active', 0)
            to_log = f'#checkpoint_stop {session.login}'
            await course.auto_close()
        else:
            to_log = None
    elif room == 'RESTART':
        course.set_active_teacher_room(student, 'active', 1)
        course.set_active_teacher_room(student, 'teacher', session.login)
        to_log = f'#checkpoint_restart {session.login}'
    elif room == 'EJECT':
        course.set_active_teacher_room(student, 'active', 0)
        course.set_active_teacher_room(student, 'teacher', '')
        course.set_active_teacher_room(student, 'room', '')
        course.set_active_teacher_room(student, 'last_time', seconds)
        to_log = f'#checkpoint_eject {session.login}'
    else:
        if old.teacher == '':
            # A moved STOPed student must not be reactivated
            course.set_active_teacher_room(student, 'active', 1)
        course.set_active_teacher_room(student, 'teacher', session.login)
        course.set_active_teacher_room(student, 'room', room)
        to_log = f'#checkpoint_move {session.login} {room}'
    if to_log:
        await JournalLink.new(course, student).write(to_log)
    if session.is_student() and not session.is_proctor(course):
        return utilities.js_message("C'est fini.")
    return await update_browser_data(course)

async def checkpoint_bonus(request:Request) -> Response:
    """Set student time bonus"""
    student = request.match_info['student']
    bonus = request.match_info['bonus']
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        return utilities.js_message("not_proctor")
    # Information in 2 places
    course.set_active_teacher_room(student, 'bonus_time', int(bonus))
    await JournalLink.new(course, student).write(f'#bonus_time {bonus}')
    return await update_browser_data(course)

async def checkpoint_fullscreen(request:Request) -> Response:
    """Set student fullscreen : if 1 deactivate blocking red popup"""
    student = request.match_info['student']
    fullscreen = request.match_info['fullscreen']
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        return utilities.js_message("not_proctor")
    # Information is stored in 2 places
    course.set_active_teacher_room(student, 'fullscreen', int(fullscreen))
    await JournalLink.new(course, student).write(f'#fullscreen {fullscreen}')
    return await update_browser_data(course)

async def checkpoint_add_remark(request:Request) -> Response:
    """Add a remarks about a student"""
    student = request.match_info['student']
    remark = request.match_info['remark']
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        return utilities.js_message("not_proctor")
    infos = course.active_teacher_room[student]
    remarks = infos.remarks
    if remarks:
        remarks += '\n'
    remarks += time.strftime('%Y-%m-%d %H:%M:%S ') + remark
    course.set_active_teacher_room(student, 'remarks', remarks)
    return await update_browser_data(course)

async def home(request:Request) -> Response:
    """Test the user rights to display the good home page"""
    session = await Session.get_or_fail(request)
    if session.is_student():
        login = ''
    else:
        login = get_login(request)
    if not login:
        login = session.login
        if session.is_root():
            return await adm_root(request)
        if not session.is_student():
            return await checkpoint_list(request)
    # Student

    now = time.time()
    courses = sorted(CourseConfig.configs.items())
    data = []
    for _course_name, course in courses:
        expected = (login in course.expected_students
                    or login in course.tt_list)
        if course.expected_students and not expected:
            continue
        status = course.status(login)
        feedback = course.get_feedback(login)
        if status not in ('pending', 'running') and not feedback:
            continue
        if now < course.hide_before_seconds:
            continue # Too soon to display
        data.append((course.course, course.highlight, expected, feedback,
                     course.title, course.start_timestamp, course.stop_timestamp,
                     login in course.tt_list))
    return answer(f'''{session.header(login=login)}
<script src="HIGHLIGHT/highlight.js?ticket={session.ticket}"></script>
<script src="JS/home.js?ticket={session.ticket}"></script>
<script>home({json.dumps(data)}, {await utilities.LDAP.infos(login)})</script>
''')

async def checkpoint_buildings(request:Request) -> Response:
    """Building list"""
    _session = await Session.get(request)
    return answer(
        f'BUILDINGS = {json.dumps(utilities.get_buildings())};',
        content_type='application/javascript')

async def computer(request:Request) -> Response:
    """Set value for computer"""
    _session = await Session.get(request)
    course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    message = request.match_info.get('message', '')
    building = request.match_info['building']
    column = int(request.match_info['column'])
    line = int(request.match_info['line'])
    if message:
        utilities.CONFIG.computers.append((building, column, line, message, int(time.time())))
    else:
        utilities.CONFIG.computers = utilities.CONFIG.config['computers'] = [
            bug
            for bug in utilities.CONFIG.computers
            if bug[0] != building or bug[1] != column or bug[2] != line
            ]
    utilities.CONFIG.set_value('computers', utilities.CONFIG.computers)
    return await update_browser_data(course)

async def checkpoint_message(request:Request) -> Response:
    """The last answer from the student"""
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        return utilities.js_message("not_proctor")
    course.set_parameter(
        'messages',
        [session.login, int(time.time()), request.match_info['message']],
        key='+'
        )
    return answer('')

async def get_course_config(request:Request) -> Tuple[Session,CourseConfig]:
    """Returns the session and the courses configuration"""
    course = request.match_info['course']
    if course.startswith('^'):
        session = await Session.get_or_fail(request)
        matches = CourseConfig.courses_matching(course, session)
        if not matches:
            raise web.HTTPUnauthorized(body='no_matching_session')
        class FakeConfig(CourseConfig): # pylint: disable=too-few-public-methods
            """Config for a set of sessions defined by regular expression"""
            def __init__(self, **kargs): # pylint: disable=super-init-not-called
                self.__dict__.update(kargs)
            active_teacher_room = ()
        first = min(matches, key=lambda x: x.course)
        config = FakeConfig(
            session=first.session,
            course=course,
            config=dict(first.config))
    else:
        session, config = await get_teacher_login_and_course(request)
        if not session.is_admin(config):
            raise web.HTTPUnauthorized(body='not_admin')
    return session, config

async def course_config(request:Request) -> Response:
    """The last answer from the student"""
    _session, config = await get_course_config(request)

    return answer(
        f'update_course_config({json.dumps(config.config)})',
        content_type='application/javascript')

async def adm_history(request:Request) -> Response:
    """Plain history of session changes"""
    session, config = await get_course_config(request)
    if not session.is_admin(config):
        raise web.HTTPUnauthorized(body='not_admin')
    content = []
    for i, line in enumerate(pathlib.Path(config.file_cf).read_text(encoding='utf-8').split('\n')):
        if i % 100 == 0:
            await asyncio.sleep(0)
        if line.startswith("('active_teacher_room'"):
            continue
        if not line:
            continue
        date_hour_login = '????-??-?? ??:??:?? ?'
        if '# ' in line:
            trimmed_line, date_hour_login = line.rsplit('# ', 1)
            if re.match('[-0-9]* [:0-9]*( [-.a-z0-9]+)?', date_hour_login):
                line = trimmed_line
        date, hour, login = (date_hour_login + ' ?').split(' ')[:3]
        content.append(f'{date} {hour} {login:20.20} {line}')
    return answer('\n'.join(content[::-1]), content_type="text/plain")

async def adm_unsaved(request:Request) -> Response:
    session, config = await get_course_config(request)
    if not session.is_admin(config):
        raise web.HTTPUnauthorized(body='not_admin')
    d = pathlib.Path(config.dir_session)
    try:
        journa = common.Journal((d / 'journal.log').read_text(encoding='utf-8'))
        (d / 'unsaved').write_text(journa.content, encoding='utf-8')
        process = await asyncio.create_subprocess_exec(
            'diff', '-u', d / 'questions.py', d / 'unsaved',
            stdout=asyncio.subprocess.PIPE,
            )
        diff = await process.stdout.read()
        await process.wait()
    except FileNotFoundError:
        diff = ''
    if diff:
        return answer('''<style>
        HTML {scrollbar-width: none}
        BODY {margin: 0px}
        DIV {background: #F88; position: fixed; top: 0px; z-index: 2;}
        </style>
        <div>Source</div><pre>'''
                      + html.escape(diff.decode('utf-8')) + '</pre></div>',
                      content_type="text/html")
    else:
        return answer('''<style>
        HTML{scrollbar-width:none}
        BODY{margin:0; background:#DDD; font-family:sans-serif}
        </style>Source
        <p>Le source dans l'éditeur est identique au source en production.
        ''', content_type="text/html")

async def adm_stats(request:Request) -> Response:
    """Session statistics"""
    course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    if not course:
        return answer('Cours inconnu', content_type="text/plain")
    if request.match_info['key_stats'] != course.config['key_stats']:
        return answer('Bad key', content_type="text/plain")
    stream = web.StreamResponse()
    stream.content_type = 'text/plain'
    stream.charset = 'utf-8'
    await stream.prepare(request)
    for login, state in course.active_teacher_room.items():
        journa = course.get_journal(login)
        nr_lines = 0
        if hasattr(journa, 'questions'):
            for question in journa.questions.values():
                nr_lines += len(re.split('[\n\t\r ]*\n[\n\t\r ]*', question.source))
        await stream.write(f'{login}\t{state.nr_answers}\t{nr_lines}\n'.encode('utf-8'))
    return stream

async def adm_session(request:Request) -> Response:
    """Session configuration for administrators"""
    session, config = await get_course_config(request)
    students = {login: await utilities.LDAP.infos(login)
                for login in config.active_teacher_room
               }
    return answer(
        session.header()
        + f'''
        <script>
        COURSE = {json.dumps(config.course)};
        BUILDINGS = {json.dumps(sorted(os.listdir('BUILDINGS')))};
        STUDENTS = {json.dumps(students)};
        </script>
        <script src="JS/adm_session.js?ticket={session.ticket}"></script>''')

async def adm_editor(request:Request) -> Response:
    """Session questions editor"""
    session, course = await get_teacher_login_and_course(request)
    is_admin = session.is_admin(course)
    if not is_admin:
        return answer("Vous n'êtes pas autorisé à modifier les questions.")
    file = request.match_info.get('file', 'questions.py')

    if file.endswith('questions.py'):
        compiler = 'PYTHON'
    elif file.endswith('.html'):
        compiler = 'HTML'
    elif file.endswith('.md'):
        compiler = 'MD'
    elif file.endswith('.gl'):
        compiler = 'GL'
    else:
        compiler = 'TEXT'
    return await editor(session, is_admin, course, f'{compiler}=editor:{file}')

async def get_media(request:Request) -> Response:
    """Get a media file"""
    session = await Session.get_or_fail(request)
    try:
        course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    except ValueError:
        course = None
    if not course:
        return File.get('badname.png').answer()
    if not session.is_grader(course) and not course.status(session.login).startswith('running'):
        return answer('Not allowed', content_type='text/plain')
    return File.get(f'{course.dir_media}/{request.match_info["value"]}').answer()

async def get_src(request:Request) -> Response:
    """Get a SRC file"""
    session = await Session.get_or_fail(request)
    try:
        course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    except ValueError:
        course = None
    if not course:
        return answer('Course unknown', content_type='text/plain')
    if not session.is_admin(course):
        return answer('Not allowed', content_type='text/plain')
    return File.get(f'{course.dir_src}/{request.match_info["value"]}').answer()

async def languages():
    langs = getattr(languages, 'langs', None)
    if not langs:
        process = await asyncio.create_subprocess_exec(
            'locale', '-a', stdout=asyncio.subprocess.PIPE)
        langs = await process.stdout.read()
        exit_value = await process.wait()
        languages.langs = langs = langs.decode('ascii').split()
    return langs

async def get_man(request:Request) -> Response:
    """Get a man page"""
    session = await Session.get_or_fail(request)
    try:
        course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    except ValueError:
        course = None
    if not course:
        return answer('Course unknown', content_type='text/plain')
    page = request.match_info["value"]
    if page in get_man.cache:
        return answer(get_man.cache[page])
    if page not in course.config['man_pages']:
        return answer('Are you a hacker?', content_type='text/plain')
    env = {}
    if ' ' in page:
        command, lang_short = page.split(' ', 1)
        lang = None
        for i in await languages():
            if i.startswith(lang_short):
                lang = i
                break
        if not lang:
            content = f'Ne trouve pas « {lang_short} » dans :<p>{"<br>".join(await languages())}'
            get_man.cache[page] = content
            return answer(content)
        env = os.environ
        env['LC_ALL'] = lang
        env['LANG'] = lang
        # The following 3 lines are here to hide an error message.
        # The error is with Debian 13 and may be triggered by Apparmor
        tmp = pathlib.Path('Trash/GROFF')
        tmp.mkdir(mode=0o700, parents=True, exist_ok=True)
        env['GROFF_TMPDIR'] = str(tmp.absolute())
    else:
        command = page
    process = await asyncio.create_subprocess_exec(
        'man', '-Thtml', command, env=env, stdout=asyncio.subprocess.PIPE)
    content = await process.stdout.read()
    exit_value = await process.wait()
    content = content.decode('utf-8')
    if not content:
        content = f'Page de manuel inexistante pour « {command} »'
    get_man.cache[page] = content
    return answer(content)
get_man.cache = {}

async def media_info(request:Request) -> Response:
    """Media info"""
    session = await Session.get_or_fail(request)
    course = CourseConfig.get(utilities.get_course(request.match_info['course']))
    if not course:
        return answer('Session inconnue', content_type='text/plain')
    if not session.is_admin(course):
        return answer('Not allowed', content_type='text/plain')
    style = '''<style>
    BODY { margin: 0px ; font-family: monospace, monospace; white-space: pre}
    </style>'''
    media = f'{course.dir_src}/{request.match_info["value"]}'
    if not os.path.exists(media):
        return answer(f'{style}<span style="background:#F88">File does not exists')
    s = os.stat(media)
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(s.st_mtime))
    for i, (a, b) in enumerate(zip(now, mtime)):
        if a != b:
            mtime = f'{mtime[:i]}<span style="background:#0F0">{mtime[i:]}</span>'
            break
    size = f'{s.st_size/1000}kB'
    if os.path.exists(media + '.log'):
        with open(media + '.log', encoding='utf-8') as file:
            content = file.readlines()
        modified_time = 0
        modified = False
        for line in content[::-1]:
            if modified and line.startswith('T'):
                modified_time = int(line[1:])
                break
            if line.startswith(('I', 'D')):
                modified = True
        if modified_time < s.st_mtime:
            status = ''
        else:
            status = '<span style="background: #F88">UNSAVED</span>'
    else:
        status = ''
    if media.endswith('.gl'):
        with open(media, 'r', encoding='utf-8') as file:
            content = file.read()
        grades = common.Grades([['', content]])
        grades = f' /{grades.max_grade} #grades:{grades.nr_grades} #comp:{grades.nr_competences}'
    else:
        grades = ''

    return answer(f'{style}{size:10} {status:7} {mtime} {grades}')

async def adm_building(request:Request) -> Response:
    """Get building editor"""
    session = await Session.get_or_fail(request)
    if not session.is_mapper():
        return session.message('not_mapper')
    building = request.match_info['building']
    with open(f'BUILDINGS/{building}', 'r', encoding="utf-8") as file:
        content = file.read()
    width = max(len(line) for line in content.split('\n')) + 1
    return answer(f'''{session.header()}
    <title>{building}</title>
    <form action="adm/building/{building}?ticket={session.ticket}" method="POST">
    <input type="submit">
    <b>Legend</b> :
    <style>
    TABLE {{ display:inline-block; vertical-align: middle }}
    TABLE TD {{ background: #F8F8F8 ; text-align: center }}
    </style>
    <table><tr>
    <td>| - +<td>d    <td>w     <td>s <td>c<td>p<td>r <td>l<td>h<td>g <td>a <td>b <td>e<td>v<td>^<td>&gt;<td>&lt;
    </tr><tr>
    <td>walls<td>doors<td>window<td>🖳<td>⑁<td>🖨<td>🚻<td>↕<td>♿<td>✎<td>Ⓐ<td>Ⓑ<td>👁<td>↓<td>↑<td>→   <td>←
    </tr></table><br>
    <textarea cols={width} spellcheck="false" style="height:calc(100vh - 5em)"
     name="map">{content}</textarea></form>''')

async def adm_building_store(request:Request) -> Response:
    """Store a building map"""
    session = await Session.get_or_fail(request)
    if not session.is_mapper():
        return session.message('not_mapper')
    building = request.match_info['building']
    post = await request.post()
    with open(f'BUILDINGS/{building}', 'w', encoding="utf-8") as file:
        file.write(str(post['map']).replace('\r', ''))
    utilities.get_buildings.time = 0 # Erase building cache
    return answer(f'«{building}» map recorded.')

async def write_lines(stream, lines):
    """Put CSV lines on stream"""
    if lines:
        output = io.StringIO()
        csv.writer(output).writerows(lines)
        await stream.write(output.getvalue().encode('utf-8'))

async def js_errors(request:Request) -> Response:
    """Display javascript errors"""
    # pylint: disable=too-many-branches,too-many-nested-blocks
    session = await Session.get_or_fail(request)
    if not session.is_root():
        return session.message('not_root')
    stream = web.StreamResponse()
    stream.content_type = 'text/plain'
    stream.charset = 'utf-8'
    await stream.prepare(request)
    process = await asyncio.create_subprocess_exec(
        'awk', '/     ERROR / { if ($0 != P && $0 != Q) { print($0) ; Q=P ; P=$0 ;} }',
        *sorted(glob.glob('LOGS/*-http_server'), reverse=True),
        stdout=asyncio.subprocess.PIPE,
        )
    while True:
        line = await process.stdout.readline()
        if not line:
            break
        await stream.write(line)
    process.terminate()
    return stream


async def journal(request:Request) -> StreamResponse:
    """Get a file or a ZIP"""
    session, course = await get_teacher_login_and_course(request)
    if not session.is_proctor(course):
        raise session.exception('not_proctor')
    stream = StreamResponse()
    await stream.prepare(request)
    course.streams.append(stream)
    while stream in tuple(course.streams):
        await asyncio.sleep(60)
        try:
            await stream.write(b'\n')
        except ConnectionResetError:
            try:
                course.streams.remove(stream)
            except ValueError:
                pass
    return stream

async def record_feedback(request:Request) -> Response:
    """Record feedback status"""
    session, course = await get_teacher_login_and_course(request)
    is_grader = session.is_grader(course)
    if not is_grader:
        return answer("Vous n'êtes pas autorisé à noter.")
    student = request.match_info['student']
    feedback = int(request.match_info['feedback'])
    course.set_active_teacher_room(student, 'feedback', feedback)
    return answer(f"window.update_feedback({feedback})")

async def error(request:Request) -> Response:
    """Record errors"""
    session = await Session.get_or_fail(request)
    course = request.match_info['course']
    post = await request.post()
    data = str(post['data'])
    log(f'ERROR {session.login} {course} {data}')
    return answer('console.log("error recorded")')

async def change_session_ip(request:Request) -> Response:
    """Change the current session IP"""
    session = await Session.get_or_fail(request)
    session.client_ip += '*'
    return answer('done')

async def full_stats(request:Request) -> Response:
    """All session stats"""
    session = await Session.get_or_fail(request) # await get_author_login(request)
    with open('JS/xxx-full-stats.js', 'r', encoding='utf-8') as file:
        data = file.read()
    return answer(f'''<!DOCTYPE html>
    <title>STATS</title>
    <script>STATS = {data}</script>
    <link REL="icon" href="favicon.ico?ticket={session.ticket}">
    <div id="header"></div>
    <div id="top"></div>
    <script src="JS/stats.js?ticket={session.ticket}"></script>
    ''')

async def adm_export(request:Request) -> Response:
    """Export things"""
    session, config = await get_course_config(request)
    course = request.match_info['course']
    if course.startswith('^'):
        configs = CourseConfig.courses_matching(course, session)
    else:
        configs = [config]
    data = io.BytesIO()
    with zipfile.ZipFile(data, mode="w", compression=zipfile.ZIP_DEFLATED) as zipper:
        for course in configs:
            log(f'ZIP {course.course}')
            if not session.is_admin(course):
                continue
            what = request.match_info['what'].split(' ')
            dirname = f'C5/COMPILE_{course.course.replace("=", "/")}'
            zipper.writestr(f'{dirname}/session.cf', course.create_config(what))
            await asyncio.sleep(0)
            if os.path.exists(course.dir_log) and ('Journal' in what or 'Grades' in what):
                for login in os.listdir(course.dir_log):
                    if 'Journal' in what:
                        journa = f'{course.dir_log}/{login}/journal.log'
                        if os.path.exists(journa):
                            zipper.writestr(f'{dirname}/LOGS/{login}/journal.log',
                                pathlib.Path(journa).read_text(encoding='utf-8'))
                    await asyncio.sleep(0)
                    if 'Grades' in what:
                        grades = f'{course.dir_log}/{login}/grades.log'
                        if os.path.exists(grades):
                            zipper.writestr(f'{dirname}/LOGS/{login}/grades.log',
                                pathlib.Path(grades).read_text(encoding='utf-8'))
                    await asyncio.sleep(0)
            if 'Media' in what:
                if os.path.exists(course.dir_media):
                    for media in os.listdir(course.dir_media):
                        filename = f'{course.dir_media}/{media}'
                        zipper.writestr(f'{dirname}/MEDIA/{media}',
                                pathlib.Path(filename).read_bytes())
                        await asyncio.sleep(0)
            if 'Source' in what:
                zipper.writestr(f'{dirname}/questions.py',
                    pathlib.Path(course.file_py).read_text(encoding='utf-8'))
                if os.path.exists(course.dir_src):
                    with open(course.file_loads, 'r', encoding='utf-8') as file:
                        all_files = json.loads(file.read())
                    files = set()
                    for q_files in all_files.values():
                        for a_files in q_files.values():
                            files.update(a_files)
                    for name in os.listdir(course.dir_src):
                        if name in files:
                            discname = f'{course.dir_src}/{name}'
                            if os.path.exists(discname):
                                zipper.writestr(f'{dirname}/SRC/{name}',
                                    pathlib.Path(discname).read_text(encoding='utf-8'))
                await asyncio.sleep(0)
            for i in ('Journal', 'Grades', 'Media', 'Source'):
                if i in what:
                    what.remove(i)
            if what:
                log(f'BUG WHAT={what}')

    log('ZIP big send')
    stream = web.StreamResponse()
    stream.content_type = 'application/zip'
    await stream.prepare(request)
    data.seek(0)
    while True:
        chunk = data.read(1000000)
        await stream.write(chunk)
        if not chunk:
            break
    log('ZIP end send')
    return stream

async def adm_reset(request:Request) -> Response:
    """Reset or erase things"""
    session, config = await get_course_config(request)
    course = request.match_info['course']
    if course.startswith('^'):
        configs = CourseConfig.courses_matching(course, session)
    else:
        configs = [config]
    stream = web.StreamResponse()
    stream.content_type = 'text/html'
    await stream.prepare(request)
    async def write(txt):
        txt += '\n'
        await stream.write(txt.encode('utf-8'))

    for course in configs:
        what = set(request.match_info['what'].split(' '))
        await write(f'<h1>{course.course}</h1>')
        if not session.is_admin(course):
            await write('You are not administrator')
            continue
        if 'Source' in what:
            await write('Delete session<br>')
            move_to_trash(course.dir_session)
            del CourseConfig.configs[course.dir_session]
            await asyncio.sleep(0)
            continue
        if 'Journal' in what and 'Grades' in what:
            await write('Delete students works, comments and grades<br>')
            move_to_trash(course.dir_log)
            await asyncio.sleep(0)
        else:
            if 'Journal' in what:
                for filename in glob.glob(f'{course.dir_log}/*/journal.log'):
                    await write(f'Delete {filename}<br>')
                    move_to_trash(filename)
                    await asyncio.sleep(0)
            if 'Grades' in what:
                for filename in glob.glob(f'{course.dir_log}/*/grades.log'):
                    await write(f'Delete {filename}<br>')
                    move_to_trash(filename)
                    await asyncio.sleep(0)
        if 'Journal' in what:
            JournalLink.journals_deleted(course)
        await asyncio.sleep(0)
        if 'Media' in what:
            await write('Delete all media<br>')
            move_to_trash(course.dir_media)
            await asyncio.sleep(0)
        for i in ('Journal', 'Grades', 'Media'):
            if i in what:
                what.discard(i)
        changed = []
        for line in options.DEFAULT_COURSE_OPTIONS:
            attr = line[0]
            if attr not in what:
                continue
            what.discard(attr)
            default_value = course.questions[0]['options'].get(attr, line[1])
            #print(f"{attr} Default:{default_value} Current:{course.config[attr]}", flush=True)
            if course.config[attr] != default_value:
                course.config[attr] = copy.deepcopy(default_value)
                changed.append(attr)
        for attr, default_value in (('active_teacher_room', {}), ('messages', [])):
            if attr in what and course.config[attr]:
                course.config[attr] = default_value
                changed.append(attr)
                what.discard(attr)

        if changed:
            await write(f'Reset config attributes {sorted(changed)}<br>')
            await asyncio.sleep(1)
            course.record_config()
            await write('Config history has been erased<br>')
            del CourseConfig.configs[course.dir_session]
            await asyncio.sleep(0)
            if 'Source' not in what:
                CourseConfig.get(course.dir_session)
            await asyncio.sleep(0)
        if what:
            await write(f'<b>BUG : {what}</b>')

    return stream

async def adm_import(request:Request) -> Response:
    session = await Session.get_or_fail(request)
    if not session.is_author():
        raise session.exception('not_author')
    what = set(request.match_info['what'].split(' '))
    binary_what = set(i.encode('utf-8') for i in what)
    post = await request.post()
    session_zip = zipfile.ZipFile(post['zip'].file, mode="r")
    stream = web.StreamResponse()
    stream.content_type = 'text/html'
    await stream.prepare(request)
    async def write(txt):
        await stream.write(txt.encode('utf-8'))
    async def skip():
        await write(f'<br><span style="color:#BBB">{filename}</span>')
    async def badfilename(message):
        await write(f'<br><span style="color:#F00">{message}</span>')
        await skip()
    destination = post['destination']
    if destination == 'one':
        destination = post['session']
        compiler, session_name = destination.split('=')
        if compiler not in COMPILERS:
            await write(f'Bad compiler: «{compiler}». Allowed are {COMPILERS}.\n')
            return stream
        if not utilities.good_session_name(session_name):
            await write(f'Bad session name: {session_name}.\n')
            return stream
        dirname = f'COMPILE_{compiler}/{session_name}'
        do_not_overwrite = False
        if os.path.exists(dirname):
            config = CourseConfig.get(dirname)
            if not session.is_admin(config):
                await write(f'Your are not admin of: «{dirname}».\n')
                return stream
        courses = (dirname,)
    else:
        destination = None
        courses = set()
    timestamp = time.strftime('%Y%m%d%H%M%S')
    course = ''
    for filename in session_zip.namelist():
        try:
            _c5, compiler, session_name, *data = filename.split('/')
        except ValueError:
            await skip()
            continue
        if not session_name:
            await skip()
            continue
        if not destination:
            dirname = f'{compiler}/{session_name}'
            if course != dirname:
                await write(f'<h1>{dirname}</h1>\n')
                course = dirname
                if compiler.split('COMPILE_')[1] not in COMPILERS:
                    await badfilename(f'Bad compiler: «{compiler}». Allowed are {COMPILERS}.\n')
                    continue
                if not utilities.good_session_name(session_name):
                    await badfilename(f'Bad session name: «{session_name}».\n')
                    continue
                do_not_overwrite = False
                if os.path.exists(dirname):
                    config = CourseConfig.get(dirname)
                    if not session.is_admin(config):
                        do_not_overwrite = True
                        await badfilename(f'You are not admin of: «{session_name}».\n')
                else:
                    os.mkdir(dirname)
                courses.add(course)
        if do_not_overwrite:
            await skip()
            continue
        if filename.endswith("journal.log"):
            if 'Journal' not in what:
                await skip()
                continue
        elif filename.endswith("grades.log"):
            if 'Grades' not in what:
                await skip()
                continue
        elif '/MEDIA/' in filename:
            if 'Media' not in what:
                await skip()
                continue
        elif filename.endswith("questions.py") or '/SRC/' in filename:
            if 'Source' not in what:
                await skip()
                continue
        if not data:
            await skip()
            continue
        infos = session_zip.getinfo(filename)
        if infos.is_dir():
            await skip()
            continue
        zip_time = time.mktime(infos.date_time + (0, 0, 0))
        path = pathlib.Path(f'{dirname}/{"/".join(data[:-1])}')
        path.mkdir(parents=True, exist_ok=True)
        path = path / data[-1]
        more = ''
        with session_zip.open(filename, "r") as file:
            content = file.read()
        if path.exists():
            if content == path.read_bytes():
                more = 'Unchanged content. '
            elif data[0] != 'session.cf':
                more = 'moved to Trash. '
                if zip_time < path.stat().st_mtime:
                    more += '<span style="background:#F00;color:#FFF">THE OVERWRITTEN FILE WAS MORE RECENT</span>'
                move_to_trash(path, timestamp=timestamp)
        if data[0] == 'session.cf' and more != 'Unchanged content. ':
            content_orig = content.split(b'\n')
            content = [line
                        for line in content_orig
                        if not line or line.split(b"'", 2)[1] in binary_what
                        ]
            if len(content) > 1:
                if path.exists():
                    more += f'Merge {len(content)} lines into the current file. {len(content_orig)-len(content)} not appended. '
                    content.append(b'')
                    content = b'\n'.join(content)
                    with path.open("ab") as file:
                        file.write(content)
                else:
                    content.insert(0, f"('creator', {repr(session.login)})".encode('utf-8'))
                    content = b'\n'.join(content)
                    path.write_bytes(content)
            else:
                await skip()
                continue
        else:
            path.write_bytes(content)
            os.utime(path, (0, zip_time))
        if data[0] == 'questions.py':
            journal_log = path / 'journal.log'
            if journal_log.exists():
                move_to_trash(journal_log)
                more += '«journal.log» moved to Trash. '
        await write(f'<br>{filename} {more}')

    await write('<h1>Compile and Load configs</h1>')
    for course in courses:
        await write(f'<h2>{course}</h2>')
        if not os.path.exists(course):
            os.mkdir(course)
        if not os.path.exists(f'{course}/questions.py'):
            questions = pathlib.Path(f'{course}/questions.py')
            await write(f'Create minimal {questions}')
            questions.write_bytes(b"""
class SomeQuestion(Question):
    def question(self):
        if self.version() == 'a':
            return '''Question for A'''
        return '''Question for B'''
    def tester(self):
        self.display('Nothing tested')
    def default_answer(self):
        return '''Initial answer'''
""")
        with os.popen(f'make {course}/questions.js 2>&1', 'r') as file:
            errors = file.read()
        await write(f'<pre>{html.escape(errors)}</pre>')
        await asyncio.sleep(0)
        config = CourseConfig.get(course)
        await asyncio.sleep(0)
    return stream

async def live_link(request:Request) -> StreamResponse:
    """Live link beetween the browser and the server.
    It is an uniq link for all the opened tabs.

    For the editor, it receives:
       all student actions: cursor move, scroll, keys, question change...
       It stores these in the session/login journal.
       And dispatch change to the others

    Protocol is defined in «live_link.py»
    """
    # pylint: disable=too-many-branches,too-many-statements
    session = await Session.get_or_fail(request)
    socket = web.WebSocketResponse()
    port = None
    message = None
    try:
        await socket.prepare(request)
    except:
        log('bug')
        traceback.print_exc()
        raise

    def warn(txt):
        if '-' in session.ticket:
            ticket = session.ticket.split("-", 2)[1]
        else:
            ticket = session.ticket
        msg = f'{request.remote:15} ???      WS {ticket} {session.login:20} socket={id(socket)} port={port} msg={message:.5} '
        if journa:
            msg += f'{journa.login} {journa.course.course} {journa.msg_id} {allow_edit} '
        log(msg + txt)

    journals:Dict[int,JournalLink] = {}

    async for msg in socket:
        if msg.type == WSMsgType.ERROR:
            log(f'socket connection closed with exception {socket.exception()}')
            break
        if msg.type != WSMsgType.TEXT:
            log(f'Type {msg.type}')
            break
        port, message = msg.data.split(' ', 1)
        journa, allow_edit = journals.get(port, (None, True))
        if message == '-':
            if journa:
                warn('close')
                journa.close(socket, port)
            else:
                warn('close but no journal')
            journals.pop(port, None)
            continue
        if journa and session.login != journa.login and journa.login:
            if not session.is_grader(journa.course) or message.split(' ', 1)[1][0] not in common.GRADER_ALLOWED_ACTIONS:
                # Grader is not allowed to insert or deletes character
                # in the student source code.
                warn(f'grader={session.is_grader(journa.course)} not allowed source modification')
                continue
            # Allow grader comments and moving around
        if journa:
            if journa.connections is None: # Deleted journal
                journals.pop(port, None)
                await socket.send_str(f'{port} @')
                continue
            msg_id, message = message.split(' ', 1)
            if msg_id == journa.msg_id:
                if not journa.course.running(session.login, session.hostname):
                    warn('Session not running')
                    journa.close(socket, port)
                    continue
                if message.startswith('#'):
                    warn('Not allowed via web interface')
                elif message.startswith('b+') and not message.startswith(f'b+{session.login}'):
                    warn('Hacker')
                else:
                    # warn(f'Record')
                    if message.startswith('bC') or message.startswith('b-') and journa.course.is_grader(session.login):
                        journa.erase_comment_history(int(message[2:].split(' ')[0]))
                    await journa.write(message, session.login)
                    if message.startswith('b') and journa.course.is_grader(session.login):
                        journa.course.doing_grading[session.login] = time.time()
            else:
                warn(f'Bad message ID: {msg_id}')
                await socket.send_str(f'{port} R')
                journa.close(socket, port)
        else:
            assert port not in journals
            session_name, remaining = message.split(' ', 1)
            if session_name.isdigit():
                warn('Message from closed session')
                continue
            asked_login, rorw = remaining.split(' ', 1)
            course = CourseConfig.get(utilities.get_course(session_name))
            is_proctor = session.is_proctor(course) and session.login
            allow_edit = (asked_login == session.login or session.is_grader(course)) and rorw == 'rw'
            for_editor = asked_login.startswith('FOR_EDITOR:')
            if for_editor:
                _editor_name, asked_login, for_editor = asked_login.split(':', 2)
                if session.is_admin(course):
                    allow_edit = True
            journa = JournalLink.new(course, asked_login, socket, port, for_editor, is_proctor)
            journals[port] = [journa, allow_edit]
            warn('Open socket')
            if allow_edit or is_proctor:
                content = '\n'.join(journa.content)
                if not is_proctor:
                    # Remove IP
                    content = re.sub('\nO([^ ]*)[^\n]*', '\nO\\1 ?', content)
                await socket.send_str(port + ' J' + content + '\n')
                if allow_edit:
                    await journa.write(f'T{int(time.time())}', session.login)
                    await journa.write(f'O{session.login} {session.client_ip} {port}')
            else:
                await socket.send_str(port + " JQ0\nIVous n'êtes pas autorisé à voir ce que l'étudiant a fait\n")

    for journa in tuple(JournalLink.journals.values()):
        if (not journa.course.checkpoint                     # Not an exam
                or journa.last_blur                          # Blur yet recorded
                or session.login != journa.login             # Not as a student
                or journa.course.state != 'Ready'            # Not running
                or not journa.course.running(journa.login)): # Terminated for me
            continue
        # Record a blur because not sent before
        for connection in journa.connections:
            if connection[0] is socket:
                await journa.write('B')
                break # Done for this journal even if multiple tab on it

    JournalLink.closed_socket(socket)
    warn('Close socket')
    return socket

def log(message):
    """Formatte http_server messages (same beginning than aiohttp messages)"""
    print(f'{time.strftime("%Y-%m-%d %H:%M:%S")} {message}', flush=True)

def main():
    """Run http server"""
    # Check if an upgrade is needed
    # for filename in glob.glob('COMPILE_*/*/LOGS/*/http_server.log'):
    #     translation = filename.replace('http_server', 'journal')
    #     if os.path.exists(translation):
    #         break
    #     log('='*60)
    #     log('YOU MUST RUN « ./upgrade_logs.py »')
    #     log('TO TRANSLATE ALL «http_server.log»+«comments.log» to «journal.log»')
    #     log('='*60)
    #     sys.exit(1)
    os.umask(0o077)
    app = web.Application(client_max_size=1024*1024*1024**2)
    app.add_routes([web.get('/', home),
                    web.get('/{filename}', handle()), # Only editor
                    web.get('/{filename}/V{version}', handle()), # Only editor
                    web.get('/JS/{filename:.*}', handle('JS')),
                    web.get('/CSS/{filename}', handle('CSS')),
                    web.get('/node_modules/{filename:.*}', handle('node_modules')),
                    web.get('/HIGHLIGHT/{filename:.*}', handle('HIGHLIGHT')),
                    web.get('/adm/get/{filename:.*}', adm_get),
                    web.get('/adm/get_exclude/{exclude}/{filename:.*}', adm_get),
                    web.get('/adm/answers/{course}/{students}/{filename:.*}', adm_answers),
                    web.get('/adm/root', adm_root),
                    web.get('/adm/session/{course}', adm_session), # Edit page
                    web.get('/adm/rename/{course}/{new}', adm_rename),
                    web.get('/adm/course/{course}', adm_course),
                    web.get('/adm/history/{course}', adm_history),
                    web.get('/adm/git_pull/{course}', adm_git_pull),
                    web.get('/adm/unsaved/{course}', adm_unsaved),
                    web.get('/adm/force_grading_done/{course}', adm_force_grading_done),
                    web.get('/adm/media/{course}/{action}/{media}', adm_media),
                    web.get('/adm/editor/{course}', adm_editor),
                    web.get('/adm/editor/{course}/{file}', adm_editor),
                    web.get('/adm/js_errors', js_errors),
                    web.get('/adm/building/{building}', adm_building),
                    web.get('/adm/export/{course}/{what}/{filename}', adm_export),
                    web.get('/adm/reset/{course}/{what}', adm_reset),
                    web.get('/adm/stats/{course}/{key_stats}', adm_stats),
                    web.get('/config/reload', config_reload),
                    web.get('/course_config/{course}', course_config),
                    web.get('/checkpoint/*', checkpoint_list),
                    web.get('/checkpoint/*/{filter:.*}', checkpoint_list),
                    web.get('/checkpoint/BUILDINGS', checkpoint_buildings),
                    web.get('/checkpoint/{course}', checkpoint),
                    web.get('/checkpoint/MESSAGE/{course}/{message:.*}', checkpoint_message),
                    web.get('/checkpoint/TIME_BONUS/{course}/{student}/{bonus}', checkpoint_bonus),
                    web.get('/checkpoint/FULLSCREEN/{course}/{student}/{fullscreen}', checkpoint_fullscreen),
                    web.get('/checkpoint/REMARK/{course}/{student}/{remark}', checkpoint_add_remark),
                    web.get('/checkpoint/HOSTS/*', checkpoint_hosts),
                    web.get('/checkpoint/MAPS/*', checkpoint_maps),
                    web.get('/checkpoint/{course}/{student}/{room}', checkpoint_student),
                    web.get('/journal/{course}', journal),
                    web.get('/computer/{course}/{building}/{column}/{line}/{message:.*}', computer),
                    web.get('/computer/{course}/{building}/{column}/{line}', computer),
                    web.get('/record_feedback/{course}/{student}/{feedback}', record_feedback),
                    web.get('/grade/{course}/{login}', grade),
                    web.get('/grading/{course}/{students:.*}', grading),
                    web.get('/zip/{course}', my_zip),
                    web.get('/git/{course}', my_git),
                    web.get('/media/{course}/{value}', get_media),
                    web.get('/src/{course}/{value}', get_src),
                    web.get('/man/{course}/{value}', get_man),
                    web.get('/media_info/{course}/{value}', media_info),
                    web.get('/debug/change_session_ip', change_session_ip),
                    web.get('/stats/{param}', full_stats),
                    web.get('/live_link/session', live_link),
                    web.get('/adm/restart', adm_restart),
                    web.post('/error/{course}', error),
                    web.post('/upload_course/{compiler}/{course}', upload_course),
                    web.post('/upload_media/{compiler}/{course}', upload_media),
                    web.post('/record_grade/{course}', record_grade),
                    web.post('/adm/c5/{action}', adm_c5),
                    web.post('/adm/building/{building}', adm_building_store),
                    web.post('/adm/session/{course}/{action}', adm_config),
                    web.post('/adm/import/{what}', adm_import),
                    ])
    app.on_startup.append(startup)
    logging.basicConfig(level=logging.DEBUG)

    class AccessLogger(AbstractAccessLogger): # pylint: disable=too-few-public-methods
        """Logger for aiohttp"""
        def log(self, request, response, rtime): # pylint: disable=redefined-outer-name
            path = request.path.replace('\n', '\\n')
            session = Session.session_cache.get(
                request.query_string.replace('ticket=', ''), None)
            if session:
                login = session.login
            else:
                login = ''
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {request.transport.get_extra_info('peername')[0]:15} {response.status} "
                f"{rtime:5.3f} {request.method[0]} "
                f"{request.query_string.replace('ticket=ST-', '').split('-')[0]:6} "
                f"{login or 'None':20} "
                f"{path}",
                flush=True)

    web.run_app(app, host=utilities.C5_IP, port=utilities.C5_HTTP,
                access_log_format="%t %s %D %r", access_log_class=AccessLogger,
                ssl_context=utilities.get_certificate(False))

if __name__ == '__main__':
    main()
