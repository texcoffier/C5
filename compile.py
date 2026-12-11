"""
Base class for compiler
"""

COURSE_OPTIONS = {}

def onmessage(event):
    """Evaluate immediatly the function if in the worker"""
    if event.data.splice:
        if event.data[0] == 'goto':
            print('COMPILE', event.data)
            Compile.worker.goto(event.data[1], event.data[2])
        elif event.data[0] == 'array':
            Compile.worker.shared_buffer = event.data[1]
        elif event.data[0] == 'source':
            Compile.worker.questions[event.data[1]].last_answer = event.data[2]
            Compile.worker.source = event.data[2]
        elif event.data[0] == 'indent':
            Compile.worker.run_indent(event.data[1])
        elif event.data[0] == 'reset':
            trace('Worker: Reset')
            Compile.worker.options = {}
        elif event.data[0] == 'config':
            trace('Worker: Config')
            Compile.worker.post('allow_edit', '0')
            init_needed = len(Compile.worker.options) == 0
            Compile.worker.set_config(event.data[1])
            if init_needed:
                Compile.worker.post('allow_edit', '1')
        elif event.data[0] == 'start':
            trace('Worker: Start')
            Compile.worker.goto(event.data[1], event.data[2])
            Compile.worker.start_question()
            Compile.worker.init()
            trace("Worker: init done. current_question_max=",
                    Compile.worker.current_question_max)
        elif event.data[0] == 'next_question':
            trace('Worker: Next question')
            Compile.worker.start_question()
        elif event.data[0] == 'port':
            # Message returned when the compiler ask a shared_worker to the main thread
            # Store the port to communicate with the asked shared worker
            Compile.worker.compiler_port = event.ports[0]

    else:
        if Compile.worker.shared_buffer:
            Compile.worker.shared_buffer[0] = 0
        Compile.worker.run(event.data.toString())

class Compile: # pylint: disable=too-many-instance-attributes,too-many-public-methods
    """Create the GUI and launch worker"""
    questions = []
    current_question = 0
    quest = None
    source = None
    executable = None
    execution_result = None
    execution_returns = None
    nr_eval = 0
    start_time = None
    stop_after_compile = True
    previous_source = None
    shared_buffer = []
    current_question_max = 0
    run_tester_after_exec = True
    phase = None
    nr_input = None
    options = {}
    default_options = {} # Default options for the compiler can be defined here

    def __init__(self, questions):
        trace("Worker: start")
        Compile.worker = self
        self.questions = questions
        self.allow_tip = True
        self.allow_goto = True

    def init(self):
        """Your own compiler init, for example:

             self.popup('Hello!')
        """

    def set_options(self, options):
        """Set course options and send them"""
        for key in options:
            self.options[key] = options[key]

    def send_options(self):
        """Send current options to the GUI"""
        self.post('options', self.options)

    def popup(self, message):
        """Display a popup (only one per load)"""
        self.post('eval', 'ccccc.popup(' + JSON.stringify(message) + ')')

    def set_config(self, config):
        """Record config, update old question answer, jump to the last question"""
        trace('Worker: set config')
        for key in config:
            if key not in self.options:
                self.options[key] = config[key]
        self.set_options(self.options)
        self.send_options()
        for question in self.options['ANSWERS']:
            question = Number(question)
            quest = self.questions[question]
            option = self.options['ANSWERS'][question]
            if quest and option:
                quest.round = option[2]
                quest.last_answer = option[0]
                if question >= self.current_question and option[1]:
                    if self.questions[question + 1]:
                        # Only if not after the last question
                        self.current_question_max = question + 1
        current_seed = 0
        for i, quest in enumerate(self.questions):
            quest.worker = self
            quest.index = i
            if quest.round is None:
                quest.round = 0
            if self.options['LOGIN']:
                quest.random_seed(
                    sum([1/i.charCodeAt(0) for i in self.options['LOGIN']]) + current_seed
                    )
            else:
                quest.random_seed(0) # For session admin page
            current_seed = quest.seed
        self.current_question = self.current_question_max
        quest = self.questions[self.current_question]
        if self.current_question != 0 or quest.last_answer:
            quest.random_restart()
            self.source = quest.last_answer or quest.default_answer()
            # self.start_question()

    def disable_goto(self):
        """Call to disable goto"""
        self.allow_goto = False

    def disable_tip(self):
        """Call to disable index tips"""
        self.allow_tip = False

    def run(self, source):
        """Get the source code and do all the jobs"""
        self.post('state', "started")
        try:
            if source == self.previous_source and source != '':
                self.run_after_compile()
            else:
                self.previous_source = source
                self.nr_eval += 1
                self.start_time = millisecs()
                self.source = source
                self.post('compiler', self.compiler_initial_content())
                try:
                    self.executable = self.run_compiler(source)
                except ValueError as error: # pylint: disable bare-except
                    self.post('compiler',
                        '<b style="color: #F00">' + str(error) + '</b><pre>'
                        + html(error.stack) + '</pre>')
                    return
                if self.executable:
                    self.run_after_compile()
        finally:
            if self.stop_after_compile:
                self.post('state', "stopped")

    def run_after_compile(self):
        """If the compilation was successful, run the execution"""
        self.execution_result = ''
        self.execution_returns = None
        self.post('executor', self.executor_initial_content())
        self.post('state', "running")
        self.post('tester', self.tester_initial_content())
        self.phase = 0
        self.nr_input = 0
        self.quest.all_tests_are_fine = True
        self.quest.tester_realtime_init()
        try:
            self.run_executor()
        except Error as error: # pylint: disable bare-except
            self.post('tester',
                '<b style="color: #F00">' + str(error) + '</b><pre>'
                + html(error.stack) + '</pre>')
            return
        if self.run_tester_after_exec:
            self.run_tester()
        self.post('time', self.time_initial_content())
    def restart(self):
        """Next test phase on executable"""
        self.phase += 1
        self.run_executor()
    def run_compiler(self, _source): # pylint: disable=no-self-use
        """Do the compilation"""
        self.post('compile', 'No compiler defined')
        return 'No compiler defined'
    def run_executor(self): # pylint: disable=no-self-use
        """Do the execution"""
        self.post('run', 'No executor defined')
    def run_indent(self, _source):
        """Indent the source"""
        self.post('run', 'No indenter defined')
    def start_question(self):
        """Start a new question"""
        trace("Worker: start question", self.current_question + '/' + self.current_question_max)
        if self.current_question < 0:
            return
        self.quest = quest = self.questions[self.current_question]
        quest.random_restart()
        self.post('default', [quest.index, quest.default_answer()])
        quest.random_restart()
        self.post('expected_answer', [quest.index, quest.expected_answer()])
        quest.random_restart()
        self.post('grading_ladder', [quest.index, quest.grading_ladder()])
        self.post('current_question', [self.current_question, quest.round])
        self.post('allow_edit', '0')
        if self.quest:
            self.quest.last_answer = self.source
        if self.current_question > self.current_question_max:
            self.current_question_max = self.current_question
        self.post('question', self.question_initial_content())
        quest.random_restart()
        self.post('question', quest.question())
        self.post('index', self.index_initial_content())
        self.send_options()
        self.post('allow_edit', '1')

    def goto(self, question, the_round):
        """Change question"""
        self.current_question = question
        self.questions[self.current_question].round = the_round
        self.start_question()
    def run_tester(self):
        """Do the regression tests"""
        current_question = self.current_question
        self.quest.random_restart()
        try:
            self.quest.tester()
        except Error as error:
            self.post('tester',
                '<b style="color: #F00">' + str(error) + '</b><pre>'
                + html(error.stack) + '</pre>')
            self.current_question = current_question # Keep same question
            return
        if current_question != self.current_question: # Question has been solved now
            self.good(current_question)
        if self.current_question >= len(self.questions):
            self.current_question = len(self.questions) - 1
        self.post('grading_done', 'run tester')

    def good(self, current_question=None):
        """The question has been answered correctly"""
        if self.options['GRADING']:
            return
        if current_question is None:
            current_question = self.current_question
        if self.question_yet_solved(current_question):
            self.current_question = current_question # Stay on the same question
            return
        self.post("good", self.source)
        option = self.options['ANSWERS'][current_question]
        if option:
            option[0] = self.source
            option[1] += 1
        else:
            self.options['ANSWERS'][current_question] = [self.source, 1, self.quest.round]
        self.current_question = current_question + 1

    def question_yet_solved(self, question):
        """Return True if the current question has been correctly answered"""
        # trace(question, self.options['ANSWERS'])
        if not self.options['ANSWERS'][question]:
            return False
        return self.options['ANSWERS'][question][1] > self.questions[question].round

    def read_input(self, hide=False):
        """Ask the webpage some input text, wait the answer."""
        self.nr_input += 1
        if self.phase or self.options['AUTO_GRADING']:
            if self.options['AUTO_GRADING'] and self.phase == 0:
                # The first execution must start the tests
                # without waiting user input
                self.quest.tester_realtime_exit(self.phase, 0, ['', ''])
                self.phase = 1
            return self.quest.tester_realtime_input(self.phase, self.nr_input-1)
        if not self.shared_buffer:
            return "SharedArrayBuffer not allowed by HTTP server"
        if not hide:
            self.post('executor', '\001\002INPUT\001')
        self.post('state', "input")
        while self.shared_buffer[0] == 0:
            Atomics.wait(self.shared_buffer, 0, 0, 100) # pylint: disable=undefined-variable
        self.post('state', "inputdone")
        if self.shared_buffer[0] == 2:
            self.post('state', "stopped")
            return '\000KILL'
            # raise ValueError('canceled')
        string = ''
        for i in self.shared_buffer[1:]:
            if i > 0:
                string += String.fromCharCode(i) # pylint: disable=undefined-variable
            elif i < 0:
                break
        self.shared_buffer[0] = 0
        return string

    ###########################################################################

    def post(self, destination, message): # pylint: disable=no-self-use
        """Send a message to a worker"""
        postMessage([destination, message]) # pylint: disable=undefined-variable

    def escape(self, text): # pylint: disable=no-self-use
        """Escape HTML chars"""
        return html(text)

    ###########################################################################

    def question_initial_content(self): # pylint: disable=no-self-use
        """Used by the subclass"""
        return '<H2><BLOCTITLE>' + self.options['question_title'] +'</BLOCTITLE></H2>'
    def tester_initial_content(self): # pylint: disable=no-self-use
        """Used by the subclass"""
        return '<H2><BLOCTITLE>' + self.options['tester_title'] + '</BLOCTITLE></H2>'
    def student_name(self):
        """Student name to be inserted in block title"""
        return (
            '<span class="fnsn" ondblclick="ccccc.send_mail()">'
            + '<tt class="truncate_sn">' + self.options['INFOS']['sn'].upper() + '</tt>'
            + ' '
            + '<tt class="truncate_fn">' + self.options['INFOS']['fn'].title() + '</tt>'
            + '<br>' + self.options['LOGIN']
            + '</span>'
        )
    def executor_initial_content(self): # pylint: disable=no-self-use
        """Used by the subclass"""
        if self.options['positions'] and (
                self.options['positions']['compiler'][0] >= 100
                or self.options['positions']['compiler'][2] >= 100
                ) and self.options['display_compile_run']:
            if self.options['automatic_compilation']:
                more = ' <span style="font-size:60%">AutoRun</span>'
            else:
                more = (' <label onclick="ccccc.user_compilation=true;ccccc.compilation_run()">'
                        + self.options['executor_title_button'] + '</label>')
        else:
            more = ''
        if self.options['GRADING']:
            more += (
            '<a style="font-family:emoji;text-decoration:none" href="mailto:'
            + self.options['INFOS']['mail']
            + '?subject=' + self.options['COURSE']
            # + '&amp;body=Bonjour.%0A%0AVotre devoir corrigé : '
            # + self.options['BASE XXX'] + '/=' + self.options['COURSE']
            # + '%0A%0ACordialement.'
            + '">✉</a>'
            )
        # Keep <!-- --> explanation is in ccccc.py
        # about : The first space is replaced by an unsecable space
        return ("<H2><!-- --><BLOCTITLE>" + self.options['executor_title'] + '</BLOCTITLE>'
            + more + self.student_name() + "</H2>")
    def compiler_initial_content(self): # pylint: disable=no-self-use
        """Used by the subclass"""
        if self.options['automatic_compilation']:
            more = ('<label type="checkbox" id="automatic_compilation" '
                    + ' onclick="ccccc.compilation_toggle(this)"'
                    + ' class="checked">'
                    + self.options['compiler_title_toggle'] + '</label>')
        else:
            if self.options['display_compile_run']:
                more = ('<label onclick="ccccc.user_compilation=true;ccccc.compilation_run()">'
                        + self.options['compiler_title_button'] + '</label>')
            else:
                more = ''
        return ('<H2><BLOCTITLE>' + self.options['compiler_title'] + '</BLOCTITLE>'
                + more + (self.options['positions']['executor'][0] >= 100 and self.student_name() or '') + '</H2>')
    def time_initial_content(self):
        """The message terminate the job. It indicates the worker time"""
        more = ' ' + self.current_question_max
        if self.allow_goto:
            more += 'G'
        return '#' + self.nr_eval + ' ' + (millisecs() - self.start_time) + 'ms' + more
    def index_initial_content(self):
        """Used by the subclass"""
        texts = ['<style></style>']
        tips = []
        for i, quest in enumerate(self.questions):
            if self.allow_goto:
                link = 'onclick="ccccc.goto_question(' + i + ')"'
            else:
                link = ''
            html_class = []
            if i == self.current_question:
                html_class.append('current')
                link = ''
            if self.question_yet_solved(i):
                html_class.append('good')
            else:
                if (i <= self.current_question_max
                        or not self.options['sequential']
                        or self.options['GRADING']
                        or self.options['ANSWERS'][i]):
                    html_class.append('possible')
                else:
                    link = ''
            if self.allow_tip:
                tips.append('<div>' + self.escape(self.questions[i].__doc__) + '</div>')
            texts.append('<div class="' + ' '.join(html_class)
                          + '" style="' + quest.get_style()
                          + '" ' + link + '>' + str(i+1) + '</div>')
        return ('<div class="questions"><div class="tips">' + ''.join(tips) + '</div>' + ''.join(texts) + '</div>')
    def record_grade(self, grade_id, value):
        if self.options['GRADING']:
            self.post('record_grade', [grade_id, value])
