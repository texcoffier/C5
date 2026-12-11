"""
Functions common to Python and Javascript

Overwrittable by xxx_local.py
"""

# pylint: disable=eval-used

GRADER_ALLOWED_ACTIONS = 'dGbTt'

def bind(fct, _obj):
    """Bind the function to the object: nothing to do in Python
    But Rapyd script do something.
    So this function is really needed!
    """
    return fct

try:
    Object # pylint: disable=pointless-statement
    def replace_regexp(txt, regexp, value):
        return txt.replace(RegExp(regexp, 'g'), value)
    def protect_regexp(txt):
        return txt.replace(RegExp('([.*+?[()\\\\$^])', 'g'), '\\$1')
    def replace_all(txt, regexp, value):
        return txt.replace(RegExp(protect_regexp(regexp), "g"), value)
    def is_string(x):
        # isinstance not working because 'str' redefined.
        return x.toLowerCase
    PYTHON = False
except NameError:
    def replace_regexp(txt, regexp, value):
        import re
        return re.sub(regexp, value, txt)
    def replace_all(txt, regexp, value):
        return txt.replace(regexp, value)
    def is_string(x):
        return isinstance(x, str)
    PYTHON = True

def normalize_login(login):
    """In order to have a uniq login string"""
    return login.lower()

def normalize_logins(logins):
    """Normalize logins in a string with separators [ \n\t]"""
    result = ''
    login = ''
    for char in logins:
        if char in ' \n\t':
            result += normalize_login(login) + char
            login = ''
        else:
            login += char
    return result + normalize_login(login)

def student_id(login):
    """Returns the student ID"""
    return login

def protect_crlf(text):
    """Normalize lines separators"""
    return replace_all(replace_all(text, '\r', ''), '\n', '\000')

def unprotect_crlf(text):
    """Recover lines separators"""
    return replace_all(text, '\000', '\n')

POSSIBLE_GRADES = ":([?],)?[-0-9,.]+$"
DT_MERGE = 60 # Insert/Delete in the same DT_MERGE seconds are merged on version tree
TIME_DY = 20 # Horizontal scrollbar width
TIME_DX = 20 # Vertical scrollbar width

if PYTHON:
    import re
    re_match = re.match
    def re_sub(pattern, replacement, string):
        """Only first replacement"""
        return re.sub(pattern, replacement, string, 1)
else:
    def re_match(pattern, string):
        """As in Python"""
        return string.match(RegExp('^' + pattern))
    def re_sub(pattern, replacement, string):
        """Only first replacement"""
        return string.replace(RegExp(pattern), replacement)

class Grade:
    """Pattern:  text_before {label:key:-1,0,0.5,1,2}
    If key does not starts with a digit it is a competence.
    """
    def __init__(self, text_before, label, key, grades):
        self.text_before = text_before
        self.label = label
        self.key = self.key_original = key
        self.grades = grades
        self.is_competence = key and not key.split('\t')[-1].isdigit()

    def with_key(self):
        if self.label == '':
            return self.text_before
        return self.text_before + '{' + self.label + ':' + self.key + ':' + ','.join(self.grades) + '}'
class Grades:
    def __init__(self, notations):
        """
        Notation if a list of [question_id, notation]
        If question_id == '' then it is the global grading ladder.
        """
        self.content = [] # grades and competence
        self.grades = [] # Only grades, not competences
        self.competences = [] # Only competences, not grades
        self.grade_by_key = {}
        self.nr_grades = self.nr_competences = self.max_grade = 0
        for question_id, notation in notations:
            grade_key_max = 0
            text = ''
            for i, item in enumerate(notation.split('{')):
                options = item.split('}')
                if len(options) == 1 or not re_match('.*' + POSSIBLE_GRADES, options[0]):
                    if i != 0:
                        text += '{'
                    text += item
                    continue
                grade_label = re_sub(POSSIBLE_GRADES, '', options[0])
                grade_grades = re_sub('.*:', '', options[0]).split(',')
                if ':' in grade_label:
                    grade_label, grade_key = grade_label.split(':')
                    try:
                        if grade_key_max < int(grade_key):
                            grade_key_max = int(grade_key)
                    except: # pylint: disable=bare-except
                        pass
                    if question_id != '':
                        grade_key = str(question_id) + '\t' + str(grade_key)
                else:
                    grade_key = None
                grade = Grade(text, grade_label, grade_key, grade_grades)
                if grade.key in self.grade_by_key:
                    grade.key = None # Remove duplicate key (the second one)
                self.grade_by_key[grade_key] = grade
                self.content.append(grade)
                if grade.is_competence:
                    self.nr_competences += 1
                    self.competences.append(grade)
                else:
                    self.nr_grades += 1
                    if grade.grades:
                        self.max_grade += float(grade.grades[-1])
                        self.grades.append(grade)
                text = '}'.join(options[1:])

            # Add missing identifiers
            for grade in self.content:
                if len(grade.grades) and (grade.key is None or grade.key == ''):
                    if grade.is_competence:
                        i = grade.key_original
                        while i in self.grade_by_key:
                            i += "'"
                    else:
                        grade_key_max += 1
                        i = grade_key_max
                    grade.key = str(i)
                    if question_id != '':
                        grade.key = str(question_id) + '\t' + str(grade.key)
                    self.grade_by_key[grade.key] = grade
            self.content.append(Grade(text, '', '', []))

    def nr_grades_and_competences(self):
        return self.nr_grades + self.nr_competences

    def with_keys(self):
        content = []
        for grade in self.content:
            content.append(grade.with_key())
        return ''.join(content)

    def get_html(self, content, source):
        """Add the grading HTML in content string list.
        Returns the number of grades.
        """
        content.append('<pre>')
        use_triangle = False
        for grade in self.content:
            if grade.text and '▶' in grade.text:
                use_triangle = True
                break
        nr_grades = 0
        global_grading = True
        for grade in self.content:
            if global_grading and '\t' in grade.key:
                content.append('<hr>')
                global_grading = False
            for line in grade.text_before.split('\r\n'):
                line_clean = line.replace('▶', '').strip()
                if (len(line) <= 5 # Too short line
                        or use_triangle and '▶' not in line # ▶ is required
                        or len(source.split(RegExp(
                            protect_regexp(line_clean)))) != 2 # Duplicate line
                        ):
                    line = '<span>' + html(line) + '</span>'
                else:
                    line = '''<span
                        onclick="ccccc.goto_source_line(this.textContent.replace('▶', '').strip())"
                        class="link">''' + html(line) + "</span>"
                content.append(line)
                content.append('\n')
            content.pop()
            if len(grade.label):
                if grade.is_competence:
                    content.append('<span class="competence">')
                else:
                    content.append('<span class="grade_value">')
                nr_grades += 1
                content.append(grade.label)
                for choice in grade.grades:
                    content.append('<button g="' + grade.key + '" v="'
                                    + choice + '">' + choice + '</button>')
                content.append('</span>')
            else:
                content.append('\n')
        content.append('</pre>')
        return nr_grades

try:
    nice_date(0)
except: # pylint: disable=bare-except
    time = __import__('time')
    def nice_date(seconds, secs=False):
        if secs:
            time_format = '%Y-%m-%d %H:%M:%S'
        else:
            time_format = '%Y-%m-%d %H:%M'
        return time.strftime(time_format, time.localtime(seconds))

def parse_grading(history, fast=False):
    """Get grading dictionary from text history"""
    grading = {}
    if not history:
        return grading
    for line in history.split('\n'):
        if line:
            seconds, login, key, grade = eval(line)
            if grade:
                if fast:
                    grading[key] = grade
                else:
                    grading[key] = [grade, nice_date(seconds, secs=True) + '\n' + login]
            else:
                if key in grading:
                    del grading[key]
    return grading

# Journal management.
# Common between server and browser.
#
# <index> is a line number in the journal. 0 is before anything
# Journal content:
#    'T<seconds>     # Timestamp
#    'O<login> <IP>' # Open connection
#    'C'             # Close connection
#    'G<index>'      # Goto in the past
#    'Q<question>'   # Create question
#    'P<position>'   # Cursor position change in the text
#    'L<line>'       # Line number on screen top
#    'I<text>'       # Insert the text \\ and \n are specials
#    'D<number>'     # Delete the indicated number of characters.
#    '#<text>'       # Debugging information
#    'H<lines>'      # Number of displayed source lines
#    'F'             # Focus
#    'B'             # Blur
#    'S<name>'       # Student saved the source
#    'c<error>'      # error = 100 * #errors + #warnings
#    't<tag>'        # Add a tag
#    'g'             # Question passed (good)
#    'b<description> # A bubble comment
#    'd<defaultraw>' # The default text to use (question creation or use the new default)
#    'R'             # Question next round.

class QuestionStats:
    def __init__(self):
        self.start = None               # <index> of the question creation
        self.head = None                # <index> of the last version
        self.tags = []                  # [['', None]]        # List[Tuple[<tag>, <index>]]
        self.good = 0                   # +1 on each round
        self.last_default_raw = '∅'     # Last default RAW
        self.current_default_raw = '∅'  # Current default in use RAW
        self.source_old = ''            # The previous source value (for pop())
        self.source = ''                # The current source
        self.last_tagged_source = ''    # The last saved source (for green diff)
        self.round = 0                  # Question round (+1 when student asks next version)
        self.form = False
    def can_put(self, position, char='0'):
        return (
            self.current_can_put[position] == '✽'
            or self.current_can_put[position] == '♯' and char in '0123456789. '
        )
    def dump(self):
        return f'start={self.start}, head={self.head}, good={self.good}, bytes={len(self.source)}, {self.tags}'
    def get_current_default(self):
        if self.current_default_raw != '∅':
            return self.current_default
        # For old journals
        return replace_regexp(self.last_default_raw, '[♯✽]', ' ')
    def set_current_default_raw(self, value):
        """The current default has changed"""
        if PYTHON:
            self.current_default = self.current_default_raw = value
            return
        if '=editor' in COURSE:
            self.current_default = self.current_default_raw = value
            return
        trace("Set current_default_raw", value)
        def replace_hash(txt):
            return replace_regexp(txt, '.', '♯')
        can_put = replace_regexp(value, '<£[^£]*£>', replace_hash)
        def replace_star(txt):
            return replace_regexp(txt, '.', '✽')
        can_put = replace_regexp(can_put, '<§[^§]*§>', replace_star)
        def replace_space(txt):
            return '  ' + txt[2:-2] + '  '
        current_default = replace_regexp(value, '<£[^£]*£>', replace_space)
        current_default = replace_regexp(current_default, '<§[^§]*§>', replace_space)
        current_default = replace_regexp(current_default, '[♯✽]', ' ')
        self.current_can_put = can_put
        self.current_default_raw = value
        self.current_default = current_default
        self.form = self.current_default_raw != self.current_default

class Bubble:
    last_comment_change = None # Line number of the last comment change
    def __init__(self, description):
        items = description.split(' ')
        self.login = items[0]
        self.pos_start, self.pos_end, self.line, self.column, self.width, self.height = [float(i) for i in items[1:7]]
        self.comment = unprotect_crlf(' '.join(items[7:]))
    def str(self):
        if PYTHON:
            return self.login+' '+str(self.pos_start)+' '+str(self.pos_end)+' '+str(self.line)+' '+str(self.column)+' '+str(self.width)+' '+str(self.height)+' '+self.comment
        return self.login+' '+self.pos_start+' '+self.pos_end+' '+self.line+' '+self.column+' '+self.width+' '+self.height+' '+self.comment
class Journal:
    def __init__(self, lines=None):
        self.position = self.content = self.scroll_line = self.height = None
        self.remote_update = self.question = None
        self._tree = self._tree_question = self.last_event = None
        self.timestamp = 0
        self.fullscreen_disabled = 0
        self.actions = {
            'G': bind(self.action_G, self),
            'T': bind(self.action_T, self),
            'Q': bind(self.action_Q, self),
            'P': bind(self.action_P, self),
            'L': bind(self.action_L, self),
            'I': bind(self.action_I, self),
            'D': bind(self.action_D, self),
            'O': bind(self.action_O, self),
            'C': bind(self.action_C, self),
            'H': bind(self.action_H, self),
            'S': bind(self.action_S, self),
            '#': bind(self.action_debug, self),
            'c': bind(self.action_c, self),
            'g': bind(self.action_g, self),
            't': bind(self.action_t, self),
            'F': bind(self.action_F, self),
            'B': bind(self.action_B, self),
            'b': bind(self.action_b, self),
            'd': bind(self.action_d, self),
            'R': bind(self.action_R, self),
        }
        self.questions = {}
        self.cache = {}
        self.children = []
        self.bubbles = []
        self.timestamps = []
        self.blur_times = {}
        self.clear_pending_goto()
        self.offset_x = None
        self.offset_y = None
        if lines:
            self.init(lines)
        else:
            self.lines = []

    def init(self, journal):
        if journal == '' or journal == '\n':
            self.lines = []
        else:
            self.lines = journal.split('\n')
            self.lines.pop()
        self.evaluate(self.lines, 0)
        for q in self.questions:
            question = self.questions[q]
            if question.current_default_raw == '∅':
                trace("Fix old journal without 'd' action", q)
                question.set_current_default_raw(question.last_default_raw)

    def record_default(self, question, default_answer_raw):
        """Create question and record default answer for the question"""
        if question in self.questions:
            self.questions[question].last_default_raw = default_answer_raw
            return
        trace("Store default answer", question, default_answer_raw)
        q = QuestionStats()
        self.questions[question] = q
        q.last_default_raw = default_answer_raw

    def clear_pending_goto(self):
        """No currently pending goto in the past"""
        self.pending_goto = False
        self.pending_goto_history = []
    def get_question(self, index):
        """Get journal position for a question"""
        return self.questions[index]
    def action_Q(self, value, start):
        """New question"""
        if start:
            self.children[start-1] = []
        self.content = ''
        self.position = 0
        self.scroll_line = 0
        self.round = 0
        self.good = 0
        self.question = int(value)
        if start is not None:
            if self.question in self.questions:
                question = self.questions[self.question]
            else:
                question = self.questions[self.question] = QuestionStats()
            question.start = start
            question.tags.append(['', start+2])
    def action_P(self, value, _start):
        """Cursor position, 0 is before first char"""
        self.position = int(value)
    def action_L(self, scroll_line, _start):
        """The line number at the screen top"""
        if scroll_line.isdigit():
            self.scroll_line = int(scroll_line)
    def action_H(self, height, _start):
        """Number of displayed source line"""
        if height.isdigit():
            self.height = int(height)
    def action_t(self, tag, start):
        """Tag"""
        self.questions[self.question].tags.append((tag, start + 1)) # overwrite Save position
        self.questions[self.question].last_tagged_source = self.content
    def action_I(self, value, start):
        """Text insert"""
        string = unprotect_crlf(value)
        self.content = self.content[:self.position] + string + self.content[self.position:]
        size = len(string)
        for bubble in self.bubbles:
            if bubble.pos_end > self.position:
                bubble.pos_end += size
                if bubble.pos_start >= self.position:
                    bubble.pos_start += size
        self.position += size
    def action_D(self, value, _start):
        """Text delete"""
        value = int(value)
        for bubble in self.bubbles:
            if bubble.pos_end > self.position:
                bubble.pos_end -= value
                if bubble.pos_end < self.position:
                    bubble.pos_end = self.position
                if bubble.pos_start >= self.position:
                    bubble.pos_start -= value
                    if bubble.pos_start < self.position:
                        bubble.pos_start = self.position
        self.bubbles = [bubble
                        for bubble in self.bubbles
                        if bubble.pos_end > bubble.pos_start
                       ]
        self.content = self.content[:self.position] + self.content[self.position + value:]
    def update_tree(self, value, start):
        """Update tree"""
        if start is None:
            return
        self.children[start-1] = []
        self.children[int(value) - 1].append(start)
    def action_G(self, value, start):
        """Goto in the past.
        The value is index of the line after the goal"""
        if value in self.cache:
            self.position, self.content, self.scroll_line, self.height, self.question, bubbles, self.round, self.good = self.cache[value]
            self.bubbles = [Bubble(i) for i in bubbles]
            self.update_tree(value, start)
            return
        index = int(value) - 1
        lines = []
        while True:
            line = self.lines[index]
            action = line[0]
            if action in 'PIDLbHd': # Position/Insert/Delete/Line/Bubble/Height/Default
                lines.append(line)
                index -= 1
            elif action in 'TOC#ScgtFBR':
                # Time/Open/Close/Debug/compile/good/tag/Focus/Blur/Round
                index -= 1
                if index < 0:
                    break
            elif action == 'G':
                index = int(line[1:]) - 1
                if index < 0:
                    break
            elif action == 'Q':
                lines.append(line)
                break
            else:
                raise ValueError('Unexpected :' + action)
        self.bubbles = []
        self.evaluate_fast(lines[::-1])
        self.cache[value] = (self.position, self.content, self.scroll_line, self.height, self.question, [i.str() for i in self.bubbles], self.round, self.good)
        self.update_tree(value, start)

    def action_T(self, value, _start):
        """Update time"""
        self.timestamp = value
    def action_O(self, _value, _start):
        """Session open login and IP"""
    def action_C(self, _value, _start):
        """Session close"""
    def action_F(self, _value, _start):
        """Focus"""
    def action_B(self, _value, _start):
        """Blur"""
    def action_debug(self, value, _start):
        """Do nothing: debug message in the logs"""
        if value.startswith('fullscreen '):
            self.fullscreen_disabled = int(value.split(' ')[1])
        elif value.startswith('bonus_time '):
            self.bonus_time = int(value.split(' ')[1])
        elif value.startswith('update_stop '):
            self.stop_timestamp = int(value.split(' ')[1])
        elif value.startswith('tt '):
            self.tt = int(value.split(' ')[1])
    def action_S(self, _value, _start):
        """Student asked to save"""
    def action_c(self, _value, _start):
        """Last compilation result, currently unused"""
    def action_g(self, _value, _start):
        """Question passed test (no argument)"""
        self.questions[self.question].good += 1
    def action_b(self, value, start):
        """Add a bubble or update it"""
        if value.startswith('+'):
            self.bubbles.append(Bubble(value[1:]))
            return
        changes = value[1:].split(' ')
        bubble_index = int(changes[0])
        bubble = self.bubbles[bubble_index]
        if value.startswith('P'):
            bubble.line = float(changes[1])
            bubble.column = float(changes[2])
        elif value.startswith('S'):
            bubble.width = float(changes[1])
            bubble.height = float(changes[2])
        elif value.startswith('C'):
            bubble.comment = unprotect_crlf(' '.join(changes[1:]))
            bubble.last_comment_change = start
        elif value.startswith('-'):
            bubble.login = ''
        else:
            raise ValueError('Bad journal')
    def action_d(self, value, _start):
        """Replace source content by the default value."""
        string = unprotect_crlf(value)
        question = self.questions[self.question]
        question.set_current_default_raw(string)
        self.content = question.get_current_default()
        self.bubbles = []
        self.position = 0
        if question.form:
            while question.current_can_put[self.position] not in ('♯', '✽'):
                self.position += 1
    def action_R(self, _value, _start):
        """Question next version"""
        self.questions[self.question].round += 1

    def evaluate_fast(self, lines):
        """Evaluate all these lines in the current state"""
        for line in lines:
            self.actions[line[0]](line[1:], None)

    def evaluate(self, lines, start):
        """Evaluate for the first time"""
        for line in lines:
            self.actions[line[0]](line[1:], start)
            start += 1
            if self.question is not None:
                if self.question in self.questions:
                    question = self.questions[self.question]
                else:
                    # Only server side (no known default texts)
                    question = self.questions[self.question] = QuestionStats()
                question.head = start
                question.source_old = question.source
                question.source = self.content
            self.children.append([start])
            self.timestamps.append(self.timestamp)

    def append(self, line):
        """Add a line in the journal"""
        trace('Journal append', line)
        self.lines.append(line)
        self.evaluate([line], len(self.lines)-1)
        self._tree = None

    def pop(self):
        """Remove the last action."""
        old = self.lines.pop()
        if old.startswith('G'):
            self.children[int(old[1:]) - 1].pop()
            self.children.pop()
            self.children[-1].append(len(self.lines))
            # The ^Z does not change the question and is always at the end.
            question = self.questions[self.question]
            question.head -= 1
            question.source = question.source_old
            self.action_G(len(self.lines), None) # Update content
            self.pending_goto = False
            self._tree = None
            return old
        raise ValueError('Unexpected pop')

    def compute_tree(self, start):
        """Return a version tree for human.
            [<index>, width, height, ...children...]
        """
        tree = [start, 0, 0]
        todo = [tree]
        nodes = [tree]

        def add(index):
            # Jump over not interesting things
            while index < len(self.lines) and self.lines[index][0] in 'GTLPH':
                if len(self.children[index]) != 1:
                    for i in self.children[index]:
                        add(i)
                    return
                index = self.children[index][0]
            if index == len(self.lines):
                todo.append([index, 0, 1])
            else:
                todo.append([index, 1, 1])
            item.append(todo[-1])
            nodes.append(todo[-1])

        while len(todo):
            item = todo.pop()
            if item[0] < len(self.children):
                for j in self.children[item[0]]:
                    add(j)

        # Compute sizes
        for node in nodes[::-1]: # From leaves to root
            if len(node) > 3:
                node[1] = 1 + node[3][1]
                height = 0
                for kid in node[3:]:
                    height += kid[2]
                node[2] = height

        # longuest firsts
        for node in nodes[::-1]: # From leaves to root
            if len(node) > 3:
                if len(node) > 4: # >= 2 children
                    swaped = True
                    while swaped:
                        swaped = False
                        for i in range(4, len(node)):
                            if node[i-1][1] < node[i][1]:
                                node[i], node[i-1] = node[i-1], node[i]
                                swaped = True
                node[1] = node[3][1] + 1

        return tree

    def parent_position(self, position, action):
        """Get the parent position.
        Go in the past until a timestamp.
        So timestamps must be inserted at the good places.
        """
        for i, children in enumerate(self.children):
            if position in children:
                if self.lines[i][0] != 'T':
                    return self.parent_position(i, action)
                if self.lines[i][0] == 'Q':
                    return position
                return i
        if position:
            return position - 1
        return 0 # not beyond the root

    def tree(self):
        if not self._tree or self._tree_question != self.question:
            self._tree_question = self.question
            self._tree = self.compute_tree(self.questions[self.question].start)
        return self._tree

    def tree_text(self, tree=None):
        """Returns an ascii art for debugging"""
        if tree is None:
            tree = self.tree()
        if tree[0] < len(self.lines):
            action = self.lines[tree[0]][0]
        else:
            action = '*'
        if len(tree) == 3:
            return [action] # No child
        lines = []
        heads = []
        for child in tree[3:]:
            heads.append(len(lines))
            for line in self.tree_text(child):
                lines.append(line)
        lines[0] = action + lines[0]
        previous = 0
        for head in heads[1:]:
            for line in range(previous + 1, head):
                lines[line] = '|' + lines[line]
            lines[head] = '└' + lines[head]
            previous = head
        for line in range(heads[-1]+1, len(lines)):
            lines[line] = ' ' + lines[line]
        return lines

    def tree_dump(self, tree=None, texts=None, indent=None):
        """Returns an ascii art for debugging"""
        if tree is None:
            tree = self.tree()
            texts = []
            self.tree_dump(self.tree(), texts, '')
            return '\n'.join(texts)
        if tree[0] < len(self.lines):
            action = self.lines[tree[0]][0]
        else:
            action = '*'
        texts.append(indent + tree[0] + ' ' + tree[1] + ' ' + tree[2] + ' : ' + action)
        indent = '    ' + indent
        for child in tree[3:]:
            self.tree_dump(child, texts, indent)

    def get_past_content(self, index):
        """Returns the content for the indicated index"""
        if self.pending_goto:
            pending = int(self.lines[-1][1:])
        else:
            pending = 0
        self.see_past(index)
        content = self.content
        if pending:
            self.see_past(pending)
        else:
            if self.pending_goto:
                self.pop()
        return content

    def display_diff(self, used_lines):
        """Diff"""
        old_content = self.get_past_content(used_lines[0])
        new_content = self.get_past_content(used_lines[-1]+1)
        text = []
        last_displayed = -1
        def append(txt):
            text.append(replace_all(replace_all(html(txt), '\n', '⏎<br>'), ' ', ' '))
        def finish():
            if last_displayed != -1 and pos - last_displayed > 80:
                i = last_displayed
                while old_content[i] and old_content[i] != '\n':
                    i += 1
                i += 1
                while old_content[i] and old_content[i] != '\n':
                    i += 1
                i += 1
                append(old_content[last_displayed:i])
        for add, pos, value in compute_diffs(old_content, new_content, merge=True):
            finish()
            if last_displayed == -1 or pos - last_displayed > 80:
                if last_displayed != -1:
                    text.append('<br>...<br>')
                start = pos - 1
                while start > 0 and old_content[start] != '\n':
                    start -= 1
                if start:
                    start -= 1
                while start > 0 and old_content[start] != '\n':
                    start -= 1
                if start:
                    start += 1
            else:
                start = last_displayed
            append(old_content[start:pos])
            if add:
                text.append('<span style="background:#080">')
                append(value)
                text.append('</span>')
                old_content = old_content[:pos] + value + old_content[pos:]
                last_displayed = pos + len(value)
            else:
                text.append('<span style="background:#A00">')
                append(old_content[pos:pos+value])
                text.append('</span>')
                old_content = old_content[:pos] + old_content[pos+value:]
                last_displayed = pos
        pos = 1000000000
        finish()
        return ('<div style="text-align:right">'
            + nice_date(self.timestamps[used_lines[0]], secs=True)
            + '</div><div class="code">') + ''.join(text) + '</div>'

    def explain(self, used_lines):
        """Explain the journal content for version feedback"""
        lines = []
        for index in used_lines:
            line = self.lines[index]
            if not line:
                continue
            if line.startswith('I'):
                text = 'Insertion de ' + (len(line)-1) + ' caractères'
            elif line.startswith('D'):
                text = 'Destruction de ' + line[1:] + ' caractères'
            elif line.startswith('b+'):
                text = 'Commentaire créé par «' + line[2:].split(' ')[0] + '»'
            elif line.startswith('bP'):
                text = 'Commentaire deplacé'
            elif line.startswith('bS'):
                text = 'Changement taille commentaire'
            elif line.startswith('b-'):
                text = 'Commentaire détruit'
            elif line.startswith('bC'):
                text = 'Changement du commentaire : «' + html(line[2:].replace(RegExp('[0-9]* '), '')) + '»'
            elif line.startswith('g'):
                text = "Objectif de l'exercice atteint"
            elif line.startswith('t') or line.startswith('S'):
                text = 'Sauvegarde'
            elif line.startswith('O'):
                infos = line[1:].split(' ')
                text = 'Connexion de «' + infos[0] + '»'
            elif line.startswith('c0'):
                text = 'Compilation sans aucun problème'
            elif line.startswith('c'):
                i = int(line[1:])
                text = 'Compilation avec ' + int(i/100) + ' erreurs et ' + i%100 + ' warnings'
            elif line.startswith('B'):
                text = 'Perte de focus ou plein écran'
            elif line.startswith('F'):
                text = 'Focus ou plein écran perdu : ' + self.blur_times[index] + ' secondes'
            elif line.startswith('d'):
                text = 'Initialisation avec la réponse par défaut'
            elif line.startswith('R'):
                text = 'Nouvelle version de la question'
            else:
                continue
            lines.append(text)
        if len(lines) > 1 or lines[0][0] in 'ID':
            return self.display_diff(used_lines)
        lines = ['<br>'.join(lines)]
        if SESSION_LOGIN in CONFIG['roots']:
            lines.append('<pre style="font-size: 50%">')
            done = {}
            def line_text(i):
                done[i] = True
                return (str(i) + ' '
                    + self.timestamps[i] + ' '
                    + self.children[i] + ' '
                    + html(self.lines[i] or '')
                    + '\n')
            next_one = used_lines[0]
            for i in used_lines:
                if next_one != i:
                    lines.append(line_text(next_one))
                    if next_one+3 < i:
                        lines.append('...\n')
                    elif next_one+3 == i:
                        lines.append(line_text(next_one+1))
                if not done[i-1]:
                    lines.append(line_text(i-1))
                lines.append('<b>' + line_text(i) + '</b>')
                next_one = int(i)+1
            lines.append(line_text(next_one))
        return ('<div style="text-align:right">'
            + nice_date(self.timestamps[used_lines[0]], secs=True)
            + '</div>' + ''.join(lines))

    def create_line_list(self, tree):
        """Extracts one line per tree version"""
        class Line:
            def __init__(self, parent_line=None, index_start=0):
                self.items = []
                self.last_x = 0
                self.parent_line = parent_line
                self.index_start = index_start
            def append(self, index, nb_i, nb_d, index_start):
                self.items.append([index, nb_i, nb_d, index_start, self])

        line_list = [Line()]
        todo = [[tree, line_list[0]]]
        while len(todo):
            tree, line = todo.pop()
            action = self.lines[tree[0]] or '✍'
            if len(tree) == 4:
                timestamp = self.timestamps[tree[0]]
            else:
                timestamp = 0
            char = action[0]
            if char == 'I':
                nb_i = 1
            else:
                nb_i = 0
            if char == 'D':
                nb_d = 1
            else:
                nb_d = 0
            index_start = tree[0]
            if char in ('I', 'D', 'P', 'L', 'H', 'b', 'd'):
                if char == 'b':
                    mergeable = ('P', 'L', 'H', 'b')
                else:
                    mergeable = ('I', 'D', 'P', 'L', 'H')
                while len(tree) == 4: # Merge only if there is no branch
                    next_line = tree[3][0]
                    if not self.lines[next_line]:
                        break
                    if (self.timestamps[next_line] - timestamp) > DT_MERGE and char != 'b':
                        break
                    next_char = self.lines[next_line][0]
                    if next_char not in mergeable:
                        break # Only merge D and I and P
                    char = next_char
                    if char == 'I':
                        nb_i += 1
                    elif char == 'D':
                        nb_d += 1
                    tree = tree[3]
            line.append(tree[0], nb_i, nb_d, index_start)
            if len(tree) > 3:
                todo.append([tree[3], line])
                for child in tree[4:]:
                    new_line = Line(line, tree[0])
                    line_list.append(new_line)
                    todo.append([child, new_line])
        return line_list

    def get_elements_to_draw(self, line_list, line_height):
        """Collapse line and return elements to draw.
        They are sorted by time. Not version.
        """
        changes = []
        last_line = 0
        line_segments = [] # Used segments
        for i, line in enumerate(line_list):
            if i == 0:
                line.line = 0
                line_segments.append([0, line.items[-1][0]])
            else:
                # Search free space
                usable = False
                j = line.parent_line.line + 1
                for used_spaces in line_segments[j:]:
                    usable = True
                    for start, stop in used_spaces:
                        if line.index_start < stop and line.items[-1][0] > start:
                            usable = False
                            break
                    if usable:
                        line_segments[j].append([line.index_start, line.items[-1][0]])
                        line.line = j # Can collapse current line in previous one
                        break
                    j += 1
                if not usable:
                    line.line = len(line_segments)
                    line_segments[j] = [[line.index_start, line.items[-1][0]]]

            line.y = (line.line+1)*line_height + 0.5
            if line.line > last_line:
                last_line = line.line
            for item in line.items:
                changes.append(item)
        def sort_index(a, b):
            return a[0] - b[0]
        changes.sort(sort_index)
        return changes

    def draw_changes(self, ctx, changes, size, zoom, mouse_x, mouse_y):
        """Display all the version changes"""
        font_size = int(5 * size / 5)
        size_id = size - zoom
        center = zoom/2
        descent = font_size / 10
        arrow = zoom # Arrow size

        def draw_ID(_action, x, y):
            """Some Insert and deletes"""
            znb_i = nb_i
            znb_d = nb_d
            nb_id = znb_i + znb_d
            if nb_id > size_id:
                znb_i = size_id * znb_i / nb_id
                znb_d = size_id * znb_d / nb_id

            x += center
            y += -zoom + 0.5
            ctx.strokeStyle = '#F88'
            ctx.beginPath()
            ctx.moveTo(x, y)
            y -= znb_d
            ctx.lineTo(x, y)
            ctx.stroke()
            ctx.strokeStyle = '#8F8'
            ctx.beginPath()
            ctx.moveTo(x, y)
            y -= znb_i
            ctx.lineTo(x, y)
            ctx.stroke()
            return zoom
        def draw_c(action, x, y):
            "Compilation"
            y += 0.5
            value = int(action[1:])
            if value == 0:
                ctx.fillStyle = '#0A0'
            elif value < 100:
                ctx.fillStyle = '#FA0'
            else:
                ctx.fillStyle = '#F00'
            ctx.beginPath()
            ctx.moveTo(x-center-1, y)
            ctx.lineTo(x+1, y-zoom-1)
            ctx.lineTo(x+center+3, y)
            ctx.fill()
            return 1
        def draw_R(action, x, y):
            "New round"
            y += 0.5
            ctx.strokeStyle = '#000'
            ctx.beginPath()
            ctx.moveTo(x+center, y - zoom + 0.5)
            ctx.lineTo(x+center, y - size - 0.5)
            ctx.stroke()
            return zoom
        def draw_O(_action, x, y):
            "Connection"
            ctx.strokeStyle = '#88F'
            ctx.beginPath()
            ctx.moveTo(x+center, y - zoom + 0.5)
            ctx.lineTo(x+center, y - size - 0.5)
            ctx.stroke()
            draw_B.start = index - 2
            return zoom
        def draw_t(action, x, y):
            "Tag"
            ctx.font = font_size + "px sans"
            char = action[1:]
            width = ctx.measureText(char).width
            ctx.fillStyle = '#DDD'
            ctx.beginPath()
            ctx.rect(x - 0.5, y - size + 0.5, width + 1, size - 1)
            ctx.fill()
            ctx.fillStyle = '#00F'
            ctx.fillText(char, x, y - descent)
            return int(width) + 1
        def draw_char(char, x, y, font="px emoji"):
            """An icon"""
            ctx.font = font_size + font
            ctx.fillStyle = '#000'
            ctx.fillText(char, x, y - descent - 1)
            return int(ctx.measureText(char).width)
        def draw_b(_action, x, y):
            return draw_char('#', x, y, font="px sans")
        def draw_B(_action, _x, _y):
            draw_B.start = index
            return 1
        def draw_F(_action, x, y):
            if draw_B.start:
                r2 = self.timestamps[index] - self.timestamps[draw_B.start]
                r = r2 ** 0.5
                draw_B.start = None
                if r:
                    if r > size/2:
                        ctx.fillStyle = '#00000040'
                    else:
                        ctx.fillStyle = '#000'
                    ctx.beginPath()
                    ctx.arc(x + r, y - size/2 - zoom/2, r, 0, 2*Math.PI)
                    ctx.fill()
                    self.blur_times[index] = r2
                    return 2*r
            return 0
        def draw_S(_action, x, y):
            return draw_char('📩', x, y)
        def draw_g(_action, x, y):
            return draw_char('👍', x, y)
        def draw_hand(_action, x, y):
            return draw_char('✍', x, y)
        def draw_nothing(_action, _x, _y):
            return 0
        draw = {
            'D': draw_ID, 'I': draw_ID, 'c': draw_c, 't': draw_t,
            'Q': draw_nothing, 'L': draw_nothing, 'P': draw_nothing, 'T': draw_nothing,
            'H': draw_nothing, '#': draw_nothing, 'G': draw_nothing,
            'B': draw_B, 'F': draw_F,
            'b': draw_b, 'O': draw_O, 'S': draw_S, 'g': draw_g, '✍': draw_hand,
            'd': draw_nothing, 'R': draw_R}
        x = (self.offset_x or 0)
        feedback = None
        self.positions = positions = {}
        max_width = 0
        max_height = 0
        disable_ok = False
        for index, nb_i, nb_d, index_start, line in changes:
            action = self.lines[index] or '✍'
            y = line.y - (self.offset_y or 0)
            width = draw[action[0]](action, x, y)
            if width > 0:
                new_disable_ok = False
                if mouse_y < y and mouse_y >= y-size+1 and action != '✍':
                    last = line.items[-1][0] == index
                    if mouse_y < y - zoom or not action.startswith('c'):
                        ok = mouse_x >= x and (mouse_x < x + width or last)
                    else:
                        # Compilation underline
                        ok = mouse_x >= x - zoom/2 and (mouse_x < x + width + zoom/2 or last)
                        new_disable_ok = ok
                    if ok and not disable_ok:
                        lines = []
                        feedback = (x, y, width, index + 1, lines)
                        while index_start != index:
                            lines.append(index_start)
                            index_start = self.children[index_start][0]
                        lines.append(index_start)
                disable_ok = new_disable_ok
                if x != line.last_x and line.last_x:
                    # The works on another version: grey the time
                    ctx.lineWidth = size - zoom + 0.5
                    ctx.strokeStyle = '#0001'
                    ctx.beginPath()
                    ctx.moveTo(line.last_x, y - zoom - (size-zoom)/2)
                    ctx.lineTo(x, y - zoom - (size-zoom)/2)
                    ctx.stroke()
                    ctx.lineWidth = zoom
                if line.last_x == 0 and line.parent_line:
                    start_x = positions[line.index_start] + 0.5
                    x += 0.5
                    if action[0] == '✍':
                        ctx.font = font_size + "px sans"
                        ctx.fillText(hhmmss(self.timestamps[line.index_start]),
                            start_x + 1, y - size/2 - 3)
                        ctx.lineWidth = 3
                    else:
                        ctx.lineWidth = 1
                    ctx.strokeStyle = '#000'
                    ctx.beginPath()
                    ctx.moveTo(start_x, line.parent_line.y - zoom - (self.offset_y or 0))
                    if start_x == x:
                        ctx.lineTo(x, y - size)
                        ctx.lineTo(x - arrow, y - size - arrow)
                        ctx.lineTo(x + arrow, y - size - arrow)
                        ctx.lineTo(x, y - size)
                    else:
                        ctx.lineTo(start_x, y - size/2)
                        ctx.lineTo(x, y - size/2)
                        ctx.lineTo(x - arrow, y - size/2 - arrow)
                        ctx.lineTo(x - arrow, y - size/2 + arrow)
                        ctx.lineTo(x, y - size/2)

                    ctx.stroke()
                    ctx.lineWidth = zoom
                    x -= 0.5
                x += width
                line.last_x = x
                positions[index] = x
                if x > max_width:
                    max_width = x
                if y > max_height:
                    max_height = y
        return feedback, max_width, max_height + self.offset_y

    def draw_horizontal_scrollbar(self, canvas, ctx, max_width, mouse_y, changes):
        """Display horizontal scrollbar background and time label"""
        canvas_width = canvas.width - TIME_DY
        if self.offset_x is None:
            self.offset_x = Math.min(0, -max_width + canvas_width)
        if mouse_y > canvas.height - TIME_DY:
            ctx.fillStyle = "#FF0"
        else:
            ctx.fillStyle = "#FF08"
        ctx.fillRect(0, canvas.height - TIME_DY, canvas_width, TIME_DY)
        max_width = max_width - self.offset_x
        width = canvas_width * canvas_width / max_width
        x = -self.offset_x / max_width * canvas_width
        if x < 0:
            x = 0
        elif x + width > canvas_width:
            x = canvas_width - width
        ctx.fillStyle = "#0002"
        ctx.fillRect(x, canvas.height - TIME_DY + 2, width, TIME_DY - 4)

        x = 0
        ctx.font = '9px sans'
        ctx.fillStyle = "#000"
        last_date = ''
        for item in changes:
            # Displays date on the horizontal scrollbar
            pos = (self.positions[item[0]] - self.offset_x) / max_width * canvas_width
            if pos > x:
                date = nice_date(self.timestamps[item[0]])
                if date[:11] == last_date[:11]:
                    display = date[11:]
                    ctx.fillStyle = "#0008"
                else:
                    display = date[:10]
                    ctx.fillStyle = "#000"
                last_date = date
                ctx.fillText(display, pos, canvas.height - 5)
                x = pos + ctx.measureText(display).width + 5
        return x, width, max_width

    def version_tree_show(self, canvas, index):
        """Horizontal scroll of version tree to show changes on the screen"""
        if not self.positions:
            return
        if not self.positions[index]:
            return
        self.offset_x = Math.round(
            self.offset_x - self.positions[index] + canvas.offsetWidth * window.devicePixelRatio - 150)
        if self.offset_x > 0:
            self.offset_x = 0

    def draw_vertical_scrollbar(self, canvas, ctx, mouse_x, max_height):
        if mouse_x > canvas.width - TIME_DX:
            ctx.fillStyle = "#FF0"
        else:
            ctx.fillStyle = "#FF08"
        ctx.fillRect(canvas.width - TIME_DX, 0, TIME_DX, canvas.height - TIME_DY)
        ctx.fillStyle = "#0002"
        y =             self.offset_y  / max_height * (canvas.height - TIME_DY)
        dy = (canvas.height - TIME_DY) / max_height * (canvas.height - TIME_DY)
        ctx.fillRect(canvas.width - TIME_DX, y, TIME_DX, dy)

    def tree_canvas(self, canvas, event=None):
        """Draw tree in canvas.
        Return selected item"""
        box = canvas.getBoundingClientRect()
        canvas.width = Math.round(box.width * window.devicePixelRatio)
        canvas.height = Math.round(box.height * window.devicePixelRatio)

        if canvas.offsetWidth == 0 or canvas.offsetHeight == 0:
            return
        tree = self.tree()
        zoom = 2 * int(window.devicePixelRatio * canvas.width / 200) # Must be even
        size = int(4 * zoom)
        ctx = canvas.getContext("2d")
        ctx.fillStyle = '#FFF'
        ctx.strokeStyle = '#000'
        ctx.fillRect(0, 0, 10000, 10000)
        if event:
            buttons = event.buttons
        else:
            buttons = None
        if not event and self.last_event:
            # The box click trigger coloring, but the highlighted box
            # must stay highlighted on the next draw.
            event = self.last_event
        if event:
            rect = canvas.getBoundingClientRect()
            mouse_x = (event.clientX - rect.x + 2) * window.devicePixelRatio
            mouse_y = (event.clientY - rect.y) * window.devicePixelRatio
            if mouse_x < 0:
                mouse_x = 0
            elif mouse_x > canvas.width:
                mouse_x = canvas.width - 1
            if mouse_y < 0:
                mouse_y = 0
            elif mouse_y > canvas.height:
                mouse_y = canvas.height - 1
        else:
            mouse_x = mouse_y = 0
        if buttons and not self.previous_buttons:
            def update(event):
                self.tree_canvas(canvas, event)
                event.stopPropagation()
                event.preventDefault()
            window.onmousemove = update
            if mouse_x > canvas.width - TIME_DX:
                self.previous_mouse_x = mouse_x
            if mouse_y > canvas.height - TIME_DY:
                self.previous_mouse_y = mouse_y
        elif not buttons and self.previous_buttons:
            window.onmousemove = ''
            self.previous_mouse_x = None
            self.previous_mouse_y = None
        else:
            if self.previous_mouse_y:
                mouse_y = self.previous_mouse_y
            if self.previous_mouse_x:
                mouse_x = self.previous_mouse_x

        self.previous_buttons = buttons
        self.last_event = None
        ctx.lineWidth = zoom

        line_list = self.create_line_list(tree)
        changes = self.get_elements_to_draw(line_list, size + zoom)
        feedback, max_width, max_height = self.draw_changes(ctx, changes, size, zoom, mouse_x, mouse_y)
        x, width, max_width = self.draw_horizontal_scrollbar(canvas, ctx, max_width, mouse_y, changes)
        self.draw_vertical_scrollbar(canvas, ctx, mouse_x, max_height)

        if mouse_y > canvas.height - TIME_DY:
            if buttons and not self.previous_mouse_x:
                self.offset_x = int((-mouse_x + width/2) / canvas.width * max_width)
        elif mouse_x > canvas.width - TIME_DX:
            if buttons and not self.previous_mouse_y:
                self.offset_y = max_height * mouse_y / (canvas.height - TIME_DY) - (canvas.height - TIME_DY)/2
        elif feedback:
            # Top right black box with change details
            pos_x, pos_y, width, line, lines = feedback
            ctx.lineWidth = 1
            ctx.strokeStyle = '#000'
            ctx.beginPath()
            ctx.rect(pos_x-0.5, pos_y-size, width+1, size)
            ctx.stroke()
            ccccc.version_feedback.innerHTML = self.explain(lines)
            ccccc.version_feedback.style.display = 'block'
            if buttons:
                # if (mouse_x < x+width or len(tree[3:])==0):
                self.last_event = event
                ccccc.goto_line(line)
        else:
            ccccc.version_feedback.style.display = 'none'
        if event and event.type == 'wheel':
            self.offset_x += event.deltaX
            self.offset_y += event.deltaY / 2
        self.offset_x = min(0, max(self.offset_x, -max_width + canvas.width - TIME_DX))
        self.offset_y = min(max(0, self.offset_y or 0), max_height - (canvas.height - TIME_DY))
        return x

    def see_past(self, index):
        """Look in the past, but will come back to present"""
        if self.pending_goto:
            # Remove the previous see_past
            self.pop()
        if index == len(self.lines):
            # The asked past is the present
            # So we are not in the past
            return
        # if index < 3:
        #     index = 3 # Not before the question
        line = 'G' + str(index)
        if self.lines[-1] != line: # Not coming back to present
            self.pending_goto = index
            self.append(line)

    def infos(self):
        """Generic info about journal"""
        texts = [
            'position ' + str(self.position),
            'content ' + repr(self.content)[:50],
            'scroll_line ' + str(self.scroll_line),
            'height ' + str(self.height),
            'remote_update ' + str(self.remote_update),
            'question ' + str(self.question),
            'timestamp ' + str(self.timestamp)
        ]
        for i, question in sorted(self.questions.items()):
            if i >= 0:
                texts.append(str(i) + ' ' + question.dump())
        for line in self.tree_text():
            texts.append(line)
        return texts

    def dump(self):
        """Display journal content"""
        all_left = list(self.lines)
        all_right = list(self.infos())
        lines = max(len(all_left), len(all_right))
        while len(all_left) < lines:
            all_left.append('')
        while len(all_right) < lines:
            all_right.append('')

        i = 0
        for left, right in zip(all_left, all_right):
            print(('   ' + str(i))[-3:] + ' '
                  + repr(left+'                                  ')[1:20]
                  + ' ' + right)
            i += 1

def journal_regtest():
    try:
        Math.floor
    except:
        class JSON:
            pass
        json = __import__('json')
        JSON.stringify = lambda x: json.dumps(x)
    test = """
               line   content position question
             0 'Q0'     ''       '0'     '0' # Create question Q0
          ┌─>1 'Ib'     'b'      '1'     '0' # Insert a character at the current position
     ┌───>│  2 'Q1'     ''       '0'     '1' # Create question Q1
     │    │  3 'Ic'     'c'      '1'     '1'
┌───>|>┌─>└─ 4 'G1'     ''       '0'     '0' # Returns to Q0 but not last version
│    │ │     5 'Id'     'd'      '1'     '0'
│ ┌─>│>└──── 6 'G4'     'c'      '1'     '1' # Returns to Q1
│ │  └────── 7 'G2'     'b'      '1'     '0' # Returns to Q0 "last" version
│ │          8 'Ie'     'be'     '2'     '0'
│ └───────── 9 'G6'     'd'      '1'     '0' # Returns to Q0 "alternative" version
│           10 'I\\000' 'd\\n'   '2'     '0' # \\n are replaced by NUL in the journal
│           11 'P0'     'd\\n'   '0'     '0' # Change cursor position
│           12 'Ifg'    'fgd\\n' '2'     '0'
│        ┌─>13 'D1'     'fg\\n'  '2'     '0' # Delete 1 char
│        │  14 'P3'     'fg\\n'  '3'     '0'
│        │  15 'Ih'     'fg\\nh' '4'     '0'
│        └─ 16 'G13'    'fgd\\n' '2'     '0'
│           17 'P0'     'fgd\\n' '0'     '0' # Change cursor position
└────────── 18 'G4'     'c'      '1'     '1'
            19 'I+'     'c+'     '2'     '1'
            20 'I+'     'c++'    '3'     '1'
            21 'I+'     'c+++'   '4'     '1'
"""

    journa = Journal()
    for line in test.strip().split('\n')[1:]:
        _, line, _, expect_content, _, expect_position, _, expect_question, _ = line.split("'")
        journa.append(eval("'" + line + "'"))
        expect_content = "'" + expect_content +  "'"
        if journa.content != eval(expect_content):
            print('Computed content', journa.content)
            print('Expected content', expect_content)
            raise ValueError("Bad content")
        if journa.position != int(expect_position):
            print('Computed position', journa.position)
            print('Expected position', expect_position)
            raise ValueError("Bad position")
        if journa.question != int(expect_question):
            print('Computed question', journa.question)
            print('Expected question', expect_question)
            raise ValueError("Bad question")

    if journa.children != [[1,4],[7],[3],[6,18],[5],[9],[],[8],[],[10],[11],[12],[13,16],[14],[15],[],[17],[],[19],[20],[21],[22]]:
        print(journa.children)
        raise ValueError("Bad children")

    for lines, expect in [
[["Q0"], [
  [[0, 1, 1, [1, 0, 1]],
   "Q*\n"
  ],
 ]],
[["Q0", "Ia"], [
  [[0, 2, 1, [1, 1, 1, [2, 0, 1]]],
   "QI*\n"
  ],
 ]],
[["Q0", "Ia", "Ib"], [
  [[0, 3, 1, [1, 2, 1, [2, 1, 1, [3, 0, 1]]]],
   "QII*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Q1"], [
  [[0, 3, 1, [1, 2, 1, [2, 1, 1]]],
   "QII\n"
  ],
  [[3, 1, 1, [4, 0, 1]],
   "Q*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Q1", "Ic"], [
  [[0, 3, 1, [1, 2, 1, [2, 1, 1]]],
   "QII\n"
  ],
  [[3, 2, 1, [4, 1, 1, [5, 0, 1]]],
   "QI*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Q1", "Ic", "G3", "Id"], [
  [[0, 4, 1, [1, 3, 1, [2, 2, 1, [6, 1, 1, [7, 0, 1]]]]],
   "QIII*\n"
  ],
  [[3, 2, 1, [4, 1, 1]],
   "QI\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Q1", "Ic", "G3", "Id", "G5", "Ie"], [
  [[0, 4, 1, [1, 3, 1, [2, 2, 1, [6, 1, 1]]]],
   "QIII\n"
  ],
  [[3, 3, 1, [4, 2, 1, [8, 1, 1, [9, 0, 1]]]],
   "QII*\n"
  ],
 ]],
[["Q0", "Ia", "G1", "Ib"], [
  [[0, 2, 2, [1, 1, 1], [3, 1, 1, [4, 0, 1]]],
   "QI\n" +
   "└I*\n"
  ],
 ]],
[["Q0", "Ia", "G1", "Ib", "Ic"], [
  [[0, 3, 2, [3, 2, 1, [4, 1, 1, [5, 0, 1]]], [1, 1, 1]],
   "QII*\n" +
   "└I\n"
  ],
 ]],
[["Q0", "Ia", "G1", "Ib", "Ic", "Id"], [
  [[0, 4, 2, [3, 3, 1, [4, 2, 1, [5, 1, 1, [6, 0, 1]]]], [1, 1, 1]],
   "QIII*\n" +
   "└I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G1", "Ic", "Id"], [
  [[0, 3, 2, [1, 2, 1, [2, 1, 1]], [4, 2, 1, [5, 1, 1, [6, 0, 1]]]],
   "QII\n" +
   "└II*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G1", "Ic", "Id", "G1", "Ie"], [
  [[0, 3, 3, [1, 2, 1, [2, 1, 1]], [4, 2, 1, [5, 1, 1]], [7, 1, 1, [8, 0, 1]]],
   "QII\n" +
   "└II\n" +
   "└I*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G1", "Ic", "Id", "G1", "Ie", "G3", "If"], [
  [[0, 4, 3, [1, 3, 1, [2, 2, 1, [9, 1, 1, [10, 0, 1]]]], [4, 2, 1, [5, 1, 1]], [7, 1, 1]],
   "QIII*\n" +
   "└II\n" +
   "└I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G1", "Ic", "Id", "G1", "Ie", "G6", "If"], [
  [[0, 4, 3, [4, 3, 1, [5, 2, 1, [9, 1, 1, [10, 0, 1]]]], [1, 2, 1, [2, 1, 1]], [7, 1, 1]],
   "QIII*\n" +
   "└II\n" +
   "└I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G1", "Ic", "Id", "G1", "Ie", "G8", "If"], [
  [[0, 3, 3, [1, 2, 1, [2, 1, 1]], [4, 2, 1, [5, 1, 1]], [7, 2, 1, [9, 1, 1, [10, 0, 1]]]],
   "QII\n" +
   "└II\n" +
   "└II*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "G2", "Id"], [
  [[0, 4, 2, [1, 3, 2, [2, 2, 1, [3, 1, 1]], [5, 1, 1, [6, 0, 1]]]],
   "QIII\n" +
   " └I*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "G3", "Id"], [
  [[0, 4, 2, [1, 3, 2, [2, 2, 2, [3, 1, 1], [5, 1, 1, [6, 0, 1]]]]],
   "QIII\n" +
   "  └I*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "G2", "Ic", "Id", "Ie", "If"], [
  [[0, 6, 2, [1, 5, 2, [4, 4, 1, [5, 3, 1, [6, 2, 1, [7, 1, 1, [8, 0, 1]]]]], [2, 1, 1]]],
   "QIIIII*\n" +
   " └I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "G2", "Id", "G3", "Ie", "If"], [
  [[0, 5, 3, [1, 4, 3, [2, 3, 2, [7, 2, 1, [8, 1, 1, [9, 0, 1]]], [3, 1, 1]], [5, 1, 1]]],
   "QIIII*\n" +
   " |└I\n" +
   " └I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "G3", "Id", "G2", "Ie", "If"], [
  [[0, 4, 3, [1, 3, 3, [2, 2, 2, [3, 1, 1], [5, 1, 1]], [7, 2, 1, [8, 1, 1, [9, 0, 1]]]]],
   "QIII\n" +
   " |└I\n" +
   " └II*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "Id", "G2", "Ie", "If", "G3", "Ig"], [
  [[0, 5, 3, [1, 4, 3, [2, 3, 2, [3, 2, 1, [4, 1, 1]], [9, 1, 1, [10, 0, 1]]], [6, 2, 1, [7, 1, 1]]]],
   "QIIII\n" +
   " |└I*\n" +
   " └II\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "P0", "G4", "P0", "G3", "If", "P0", "G9", "P0", "G2", "Ii", "Ij", "P0", "G15", "P0", "G14", "Im", "P0"], [
  [[0, 4, 4, [1, 3, 4, [2, 2, 2, [3, 1, 1], [8, 1, 1]], [13, 2, 2, [14, 1, 1], [19, 1, 1, [21, 0, 1]]]]],
   "QIII\n" +
   " |└I\n" +
   " └II\n" +
   "  └I*\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "Id", "G2", "Ie", "G4", "If"], [
  [[0, 5, 3, [1, 4, 3, [2, 3, 2, [3, 2, 2, [4, 1, 1], [8, 1, 1, [9, 0, 1]]]], [6, 1, 1]]],
   "QIIII\n" +
   " | └I*\n" +
   " └I\n"
  ],
 ]],
[["Q0", "Ia", "Ib", "Ic", "Id", "G4", "Ie", "G2", "If"], [
  [[0, 5, 3, [1, 4, 3, [2, 3, 2, [3, 2, 2, [4, 1, 1], [6, 1, 1]]], [8, 1, 1, [9, 0, 1]]]],
   "QIIII\n" +
   " | └I\n" +
   " └I*\n"
  ],
 ]],
[["Q0", "Ia", "g", "Q1", "Id", "G3", "G2"], [
  [[0, 3, 2, [1, 2, 2, [2, 1, 1], [7, 0, 1]]],
   "QIg\n" +
   " └*\n"
  ],
  [[3, 2, 1, [4, 1, 1]],
   "QI\n"
  ],
 ]],
[["Q0", "tA", "G1", "tB", "G3", "tC"], [
  [[0, 2, 3, [1, 1, 1], [3, 1, 1], [5, 1, 1, [6, 0, 1]]],
   "Qt\n" +
   "└t\n" +
   "└t*\n"
  ],
 ]],
        ]:
        journa = Journal()
        journa.lines = lines
        journa.evaluate(lines, 0)
        if False: # Make it True to update resulats of all tests above
            text = '[' + JSON.stringify(lines) + ', [\n'
            for i in range(len(journa.questions)-1):
                journa.question = i
                text += '  [' + JSON.stringify(journa.tree()) + ',\n'
                remove = False
                for line in journa.tree_text():
                    text += '   ' + JSON.stringify(line)[:-1].replace('\\u2514', '└') + '\\n" +\n'
                    remove = True
                if remove:
                    text = text[:-3] + '\n'
                text += '  ],\n'
            text += ' ]],'
            print(text)
            continue
        for i, item in enumerate(expect):
            tree, tree2 = item
            journa.question = i
            if journa.tree() != tree:
                print('journal:', JSON.stringify(lines))
                print('children:', JSON.stringify(journa.children))
                print('expected:', JSON.stringify(tree))
                print('computed:', JSON.stringify(journa.tree()))
                raise ValueError('Bad tree')

            if journa.tree_text() != tree2[:-1].split('\n'):
                print('journal:', JSON.stringify(lines))
                print('children:', JSON.stringify(journa.children))
                print('lines:', JSON.stringify(journa.tree()))
                print('expected:', JSON.stringify(tree2))
                print('computed:', JSON.stringify(journa.tree_text()))
                raise ValueError('Bad tree')
    original_children = str(journa.children)
    for i in [5, 4, 3, 4, 5, 4, 4, 5, 5]:
        journa.see_past(i)
    journa.see_past(len(journa.lines)-1)
    if original_children != str(journa.children):
        raise ValueError('bug')

    #for lines, expected_parents in [
    #    [["Q0","Ia","Ib","Ic","Id","G4","Ie","G2","If"],
    #     [ 0,   1,   1,   2,   3,   3,   3,   1,   1 ]
    #    ],
    #    [["Q0","Ia","Q1","Ib","G2","IA","G4","IB", "G6"],
    #     [ 0,   1,   1,   3,   1,   1,   3,   3,   5]
    #    ],
    #]:
    #    journa = Journal()
    #    journa.lines = lines
    #    journa.evaluate(journa.lines, 0)
    #    parents = [journa.parent_position(i) for i in range(len(journa.lines))]
    #    if expected_parents != parents:
    #        print("children", JSON.stringify(journa.children))
    #        print("expected", JSON.stringify(expected_parents))
    #        print("computed", JSON.stringify(parents))
    #        raise ValueError('bug')

# journal_regtest()

def create_shared_worker(login='', hook=None, readonly=False):
    trace("CCCCC: Start shared worker and create uninitialized journal")
    journal = Journal()
    shared_worker = eval('new SharedWorker("JS/live_link.js' + window.location.search
        +  window.location.hash + '")')
    def reload_page(message):
        def reload_page():
            window.location.reload()
        shared_worker.port.close()
        if window.ccccc:
            ccccc.popup_message(message + "<p>La page va être rechargée.", cancel='', ok='OK',
                callback=reload_page)
        else:
            reload_page()
    def shared_worker_message(event):
        """Message from the shared worker"""
        trace("SharedWorker", event.data)
        if event.data.startswith('J'):
            journal.init(event.data[1:])
            journal.remote_update = True
            if hook:
                hook(journal)
            try:
                ccccc.terminate_init()
            except ReferenceError:
                pass # ccccc does not exist (checkpoint spy)
        elif event.data.startswith('M'):
            pass
        elif event.data.startswith('R'):
            reload_page("Il y a eu un problème de connexion.")
        elif event.data.startswith('@'):
            reload_page("La session a été détruite.")
        elif event.data.startswith('A'):
            ccccc.popup_message('<pre>' + html(event.data[1:]) + '</pre>')
        else:
            msg_id = event.data.split(' ')[0]
            message = event.data.replace(RegExp('[0-9]* '), '')
            if hook is None: # ccccc does not exist (checkpoint spy)
                ccccc.save_button.setAttribute('state', 'ok')
                if message.startswith('O') and not ccccc.really_started:
                    trace("CCCCC: initial journal update received, ask first question")
                    ccccc.really_started = True
                    if JOURNAL.question is None:
                        ccccc.worker.postMessage(['start', 0, 0])
                    else:
                        if ccccc.options['AUTO_GRADING'] and JOURNAL.question != 0:
                            trace("CCCCC: grade from the first question, not the current")
                        else:
                            ccccc.worker.postMessage(['start', JOURNAL.question, JOURNAL.questions[JOURNAL.question].round])
                if journal.lines[msg_id] == message:
                    trace("Local change")
                    return
                if journal.pending_goto:
                    journal.pop() # The local history is in the past
                    journal.clear_pending_goto()
                if window.GRADING and ccccc.add_comments == 0 and ccccc.editmode:
                    ccccc.set_editmode(1) # Keep commented version synchronized
                    ccccc.editmode.selectedIndex = 1
            if int(msg_id) != len(journal.lines):
                if int(msg_id) < len(journal.lines):
                    if journal.lines[int(msg_id)] == message:
                        error = "On a reçu un paquet déjà reçu «" + html(message) + "»"
                    else:
                        error = ("On a reçu un paquet déjà reçu avec une valeur différente «"
                            + html(message) + "» != «" + html(journal.lines[int(msg_id)]) + '»')
                else:
                    error = "Un paquet s'est perdu"
                ccccc.record_error('DESYNC ' + error)
                print(error)
                reload_page("Désynchronisation avec le serveur. " + msg_id + ' != ' + len(journal.lines)
                    + '<br>' + error)
                return
                # window.location.reload()
            journal.append(message)
            journal.remote_update = True
            if hook:
                hook(journal)
    def shared_worker_post(message):
        """Send a message to the journal"""
        if SESSION_LOGIN != LOGIN and not GRADING:
            trace('CCCCC: Not recording ' + message)
            journal.append(message)
            return
        if GRADING and not (ccccc.add_comments and message[0] in GRADER_ALLOWED_ACTIONS) or ccccc.options['feedback'] or VERSION != '':
            trace('CCCCC: Not recording ' + message)
            if message[0] not in 'LH':
                journal.append(message)
            return # To keep journals in sync
        if GRADING and message[0] == 'G' and ccccc.options['state'] == 'Ready':
            ccccc.popup_message("On ne peut pas changer de question pendant l'examen.<br>Bascule en mode bidouillage du source")
            ccccc.set_editmode(0)
            ccccc.editmode.selectedIndex = 0
            return
        if message[0] not in 'IDPTLHgG':
            shared_worker_timestamp()
        trace('CCCCC: Post ' + message)
        shared_worker.port.postMessage(len(journal.lines) + ' ' + message)
        journal.append(message)
    shared_worker.post = shared_worker_post
    def shared_worker_timestamp(seconds=None):
        """Record current time"""
        if seconds is None:
            seconds = int(millisecs() / 1000)
        if shared_worker_timestamp.last != seconds:
            shared_worker.post('T' + seconds)
            shared_worker_timestamp.last = seconds
    shared_worker.timestamp = shared_worker_timestamp
    def shared_worker_focus():
        """Window get focus and full screen"""
        if shared_worker.focused:
            return # Focus yet sent
        shared_worker.post('F')
        shared_worker.focused = True
    shared_worker.focus = shared_worker_focus
    def shared_worker_blur():
        """Window lost focus or fullscreen"""
        if not shared_worker.focused:
            # Record the focus lost on loading if it is not the first time
            if len(journal.lines) < 5 or shared_worker.focused is False:
                shared_worker.focused = False
                return # Blurred yet sent
            # Send the Blur because it is a reload in the middle of an exam.
        shared_worker.focused = False
        shared_worker.post('B')
    shared_worker.blur = shared_worker_blur
    def shared_worker_insert(position, text):
        """Insert text"""
        if journal.position != position:
            shared_worker.post('P' + position)
        shared_worker.post('I' + protect_crlf(text))
    shared_worker.insert = shared_worker_insert
    def shared_worker_delete(position, length):
        """Delete text"""
        if journal.position != position:
            shared_worker.post('P' + position)
        shared_worker.post('D' + length)
    shared_worker.delete_nr = shared_worker_delete
    def shared_worker_question(index):
        """Change question."""
        question = journal.questions[index]
        trace("Question change", index, question.start)
        journal.offset_x = None
        journal.offset_y = None
        ccccc.set_editor_visibility(True)
        if question.start is not None:
            if question.head != len(journal.lines):
                shared_worker.post('G' + question.head)
                shared_worker_timestamp() # For  Ctrl+Z
            return
        if ccccc.add_comments:
            ccccc.set_editor_visibility(False) # Must not modify editor content
            ccccc.popup_message("L'étudiant n'a rien enregistré, choisissez une autre question.")
            return # Do not create a question when commenting
        if not window.GRADING:
            shared_worker.post('Q' + index)
            shared_worker.post('d' + protect_crlf(question.last_default_raw))
    shared_worker.question = shared_worker_question
    def shared_worker_new_round():
        """New round for the current question"""
        shared_worker.post('R')
    shared_worker.new_round = shared_worker_new_round
    def shared_worker_scroll_line(line, height):
        """Scroll position"""
        shared_worker.post('L' + line)
        if height != journal.height:
            shared_worker.post('H' + height)
    shared_worker.scroll_line = shared_worker_scroll_line
    def shared_worker_save(what):
        """Student explicit Save"""
        shared_worker.post('S' + what)
    shared_worker.save = shared_worker_save
    def shared_worker_tag(tag):
        """Student explicit tag"""
        shared_worker.post('t' + tag)
    shared_worker.tag = shared_worker_tag
    def shared_worker_goto(index):
        """Goto in the past"""
        shared_worker.post('G' + index)
    shared_worker.goto = shared_worker_goto
    def shared_worker_compile(nr_errors, nr_warnings):
        """Record a compilation result"""
        shared_worker.post('c' + (100*nr_errors + nr_warnings))
    shared_worker.compile = shared_worker_compile
    def shared_worker_good():
        """Question good answer"""
        shared_worker.post('g')
    shared_worker.good = shared_worker_good
    def shared_worker_bubble(login, pos_start, pos_end, line, column, width, height, comment):
        """bubble text"""
        shared_worker.post('b+' + login + ' ' + pos_start + ' ' + pos_end + ' ' + line + ' ' + column
            + ' ' + width + ' ' + height + ' ' + protect_crlf(comment))
    shared_worker.bubble = shared_worker_bubble
    def shared_worker_bubble_position(index, line, column):
        """bubble change position"""
        shared_worker.post('bP' + index + ' ' + line + ' ' + column)
    shared_worker.bubble_position = shared_worker_bubble_position
    def shared_worker_bubble_size(index, width, height):
        """bubble change size"""
        shared_worker.post('bS' + index + ' ' + width + ' ' + height)
    shared_worker.bubble_size = shared_worker_bubble_size
    def shared_worker_bubble_comment(index, comment):
        """bubble change comment"""
        shared_worker.post('bC' + index + ' ' + protect_crlf(comment))
    shared_worker.bubble_comment = shared_worker_bubble_comment
    def shared_worker_bubble_delete(index):
        """bubble delete"""
        shared_worker.post('b-' + index)
    shared_worker.bubble_delete = shared_worker_bubble_delete

    def shared_worker_close():
        if window.ccccc:
            if ccccc.editor:
                ccccc.editor.focus() # To blur focused comment to save it
            if not ccccc.options['allow_copy_paste']:
                shared_worker.blur()
        shared_worker.port.postMessage(['CLOSE'])
    shared_worker.close = shared_worker_close
    def shared_worker_debug(text):
        """Debug text"""
        # shared_worker.post('#' + text.replace(RegExp('\n', 'g'), '\000'))
        print(text)
    shared_worker.debug = shared_worker_debug
    shared_worker.port.onmessage = shared_worker_message
    shared_worker.port.start()
    course = COURSE
    try:
        if REAL_COURSE != COURSE:
            course = REAL_COURSE.split(':')[0]
            login = 'FOR_EDITOR:' + login + ':' + REAL_COURSE.split(':')[1]
    except ReferenceError:
        pass
    window.onbeforeunload = shared_worker_close

    def load_journal():
        shared_worker.port.postMessage(['TICKET', window.location.search, course, login, BASE, readonly])
    shared_worker.load_journal = load_journal

    return shared_worker, journal

def compute_diffs_fast(old, rep):
    """Returns a list of change to change text from 'old' to 'rep'
    Triples:
       * [True, position, text to insert]
       * [False, position, number of char to delete]
    """
    diffs = []
    position = 0
    while old != '' or rep != '':
        if old == '':
            diffs.append([True, position, rep])
            break
        if rep == '':
            diffs.append([False, position, len(old)])
            break
        if old == rep:
            break
        if old.startswith(rep):
            position += len(rep)
            old = old[len(rep):]
            rep = ''
            continue
        if rep.startswith(old):
            position += len(old)
            rep = rep[len(old):]
            old = ''
            continue
        i = 0
        while old[i] == rep[i]:
            i += 1
        old = old[i:]
        rep = rep[i:]
        position += i
        if old == '' or rep == '':
            continue
        # Test a big delete or a big insert
        i = len(rep) - len(old)
        if i > 0:
            if old == rep[i:]:
                diffs.append([True, position, rep[:i]])
                break
        elif i < 0:
            if old[-i:] == rep:
                diffs.append([False, position, -i])
                break
        # Test a big replace
        # Bad idea : the indent operation will trigger a replace all
        # Think about it later.

        # Generic case (many deleted and inserts)
        # Should not test one character at a time but larger chunk.
        insert_pos = 999999
        search = old[0]
        for i, char in enumerate(rep):
            if char == search:
                insert_pos = i
                break
        delete_pos = 999999
        search = rep[0]
        for i, char in enumerate(old):
            if char == search:
                delete_pos = i
                break
        if insert_pos > delete_pos:
            diffs.append([False, position, delete_pos])
            old = old[delete_pos:]
            continue
        if insert_pos == 999999 and delete_pos == 999999:
            diffs.append([False, position, len(old)])
            diffs.append([True, position, rep])
            break
        if rep[:insert_pos] == old[delete_pos:delete_pos+insert_pos]:
            diffs.append([False, position, delete_pos])
            old = old[delete_pos:]
            continue
        diffs.append([True, position, rep[:insert_pos]])
        rep = rep[insert_pos:]
        position += insert_pos
    return diffs

def compute_diffs_fast_line(old, rep):
    """Returns a list of change to change text from 'old' to 'rep'
    Triples:
       * [True, position, line to insert]
       * [False, position, number of lines to delete]
    """
    diffs = []
    old_length = len(old)
    rep_length = len(rep)
    old_i = 0
    rep_j = 0

    while old_i != old_length and rep_j != rep_length:
        if old[old_i] == rep[rep_j]:
            old_i += 1
            rep_j += 1
            continue
        synced = False
        #print("CHECK", old_i, rep_j, repr(old[old_i]), repr(rep[rep_j]))
        for distance in range(1, 1000):
            #print("\tDistance:", distance)
            for i in range(old_i, min(old_i + distance + 1, old_length)):
                j = rep_j + distance - (i - old_i)
                if j >= rep_length:
                    continue
                #print("\t\ti:", i, 'j:', j, repr(distance), repr(old[i]), repr(rep[j]))
                if old[i] == rep[j]:
                    if i != old_i:
                        #print('\t\t\tDEL', rep_j, old[old_i:i])
                        diffs.append([False, rep_j, i-old_i])
                    for k in range(rep_j, j):
                        #print('\t\t\tADD', rep_j+k, rep[k])
                        diffs.append([True, k, rep[k]])
                    old_i = i+1
                    rep_j = j+1
                    synced = True
                    break
            if synced:
                break
        if not synced:
            break
    nbr_del = old_length - old_i
    if nbr_del:
        diffs.append([False, rep_j, nbr_del])
    for i in rep[rep_j:]:
        diffs.append([True, rep_j, i])
        rep_j += 1
    return diffs

def myers_diff(a_lines, b_lines, merge=True):
    """
    An implementation of the Myers diff algorithm.
    See http://www.xmailserver.org/diff2.pdf
    """
    frontier = {1: [0, None]}

    a_max = len(a_lines)
    b_max = len(b_lines)

    for d in range(0, a_max + b_max + 1):
        for k in range(-d, d + 1, 2):
            go_down = k == -d or k != d and frontier[k - 1][0] < frontier[k + 1][0]
            if go_down:
                x, history = frontier[k + 1]
            else:
                x, history = frontier[k - 1]
                x += 1
            y = x - k
            if 1 <= y and y <= b_max and go_down:
                history = [history, True, y-1, b_lines[y-1]]
            elif 1 <= x and x <= a_max:
                history = [history, False, y, 1]
            while x < a_max and y < b_max and a_lines[x] == b_lines[y]:
                x += 1
                y += 1
            if x >= a_max and y >= b_max:
                revert = []
                while history:
                    revert.append(history[1:])
                    history = history[0]
                revert = revert[::-1]
                if not merge:
                    return revert
                last = [None, None, None]
                compacted = []
                y = 0
                for item in revert:
                    if item[0] != last[0]:
                        if last[0] is not None:
                            compacted.append(last)
                    else:
                        if item[0]:
                            if y+1 == item[1]:
                                last[2] += item[2]
                                y += 1
                                continue
                            else:
                                compacted.append(last)
                        else:
                            if y == item[1]:
                                last[2] += 1
                                continue
                            else:
                                compacted.append(last)
                    last = item
                    y = last[1]
                if last[0] is not None:
                    compacted.append(last)
                return compacted
            if len(frontier) > 500:
                if a_lines.splice:
                    return compute_diffs_fast_line(a_lines, b_lines)
                return compute_diffs_fast(a_lines, b_lines)
            frontier[k] = (x, history)

    assert False, 'Could not find edit script'

def compute_diffs_regtest(algorithm):
    """Check if compute_diff works"""
    initials = []
    def strings(depth, prefix):
        if depth == 0:
            return
        initials.append(prefix)
        depth -= 1
        strings(depth, prefix + 'a')
        strings(depth, prefix + 'b')
    strings(6, '')

    def check_diff(initial, after):
        for insert, pos, val in algorithm(initial, after):
            if insert:
                initial = initial[:pos] + val + initial[pos:]
                if val == '':
                    raise ValueError('empty_insert')
            else:
                initial = initial[:pos] + initial[pos+val:]
        if initial != after:
            raise ValueError('bug')

    def change(initial, current, depth):
        if depth == 0:
            check_diff(initial, current)
            return
        depth -= 1
        for i in range(len(current)):
            change(initial, current[:i] + current[i:], depth)
        for i in range(len(current)+1):
            change(initial, current[:i] + 'a' + current[i:], depth)
        for i in range(len(current)+1):
            change(initial, current[:i] + 'b' + current[i:], depth)
   
    for initial in initials:
        change(initial, initial, 4)
    print('ok')

    if algorithm is not enhanced_myers:
        return

    for a, b, expected in [
        ['# pylint: disable=undefined-variable', '# pylint: able', [[False, 10, 22]]],
        ['aaaabbbb', 'aaaabbb', [[False, 7, 1]]],
        ['aaaabbbb', 'aaabbbb', [[False, 3, 1]]],
        ['aaabbbb', 'aaaabbbb', [[True, 3, 'a']]],
        ['abc.abcabcdef', 'abcabcdef', [[False, 3, 4]]],
        ['abc.abc.def', 'abcabc.def', [[False, 3, 1]]],
        ['abc.abc.def', 'abc.def', [[False, 4, 4]]],
        ['abcabc', 'abc.abcabc', [[True, 3, '.abc']]],
    ]:
        if algorithm(a, b) != expected:
            print('a        ', a)
            print('b        ', b)
            print('Expected', expected)
            print('Computed', algorithm(a, b))
            raise ValueError('bug')

def enhanced_myers(a, b, merge=True):
    if not is_string(a):
        return myers_diff(a, b, merge)
    begin = 0
    if a == b:
        return []
    if b.startswith(a):
        return [[True, len(a), b[len(a):]]]
    if a.startswith(b):
        return [[False, len(b), len(a)-len(b)]]
    while a[begin] == b[begin]:
        begin += 1
    end_a = len(a) - 1
    end_b = len(b) - 1
    while end_a >= begin and end_b >= begin and a[end_a] == b[end_b]:
        end_a -= 1
        end_b -= 1
    if end_b < begin:
        return [[False, begin, len(a) - len(b)]]
    if end_a < begin:
        return [[True, begin, b[begin:begin+len(b)-len(a)]]]
    return myers_diff(a, b, merge)

compute_diffs = enhanced_myers


def language_delimiters(language):
    """Returns a tuple:
        * String commenting until line end («//» for C)
        * String delimiters («"'» for JavaScript)
        * String starting a comment bloc («/*» for C)
        * String ending a comment bloc («*/» for C)
    """
    if language in ('python', 'shell'):
        return '#', '"\'', '\001', ''
    elif language in ('cpp', 'javascript'):
        return '//', '"\'', '/*', '*/'
    elif language == 'lisp':
        return ';', '"', '\001', ''
    elif language == 'SQL':
        return '--', "'", '\001', ''
    return '\001', '"', '\001', ''

# # Uncomment following line and run:  python3 common.py
# print(enhanced_myers('aaaa', 'aaaa'))
# print(enhanced_myers('aaaa', ''))
# print(enhanced_myers('', 'aaaa'))
# print(enhanced_myers('bbbb', 'aaaa'))
# import time
# start = time.time()
# compute_diffs_regtest(enhanced_myers)
# print(time.time() - start)
# start = time.time()
# compute_diffs_regtest(compute_diffs_fast)
# print(time.time() - start)
# start = time.time()
# compute_diffs_regtest(compute_diffs_fast_line)
# print(time.time() - start)

def session_tree(sessions, remove=0):
    """
    sessions : List[session, ...]
    returns  : List[node_name, List[nodes], List[sessions]]
    """
    keys = {'': []}
    for session in sessions:
        key = session[0][remove:]
        if '_' not in key:
            key = ''
        else:
            key = key.split('_')[0]
        if key not in keys:
            keys[key] = []
        keys[key].append(session)

    sorted_keys = list(keys)
    sorted_keys.sort()
    keys[''].sort()
    return [
        sessions[0][0][:max(0, remove-1)],
        [session_tree(keys[key], remove=remove+len(key)+1)
         for key in sorted_keys
         if key
        ],
        keys['']
        ]

def login_links(login, onmap=True):
    if not onmap:
        return login
    return (login
            + ' <a target="_blank" href="checkpoint/' + COURSE + '?ticket=' + TICKET
            + '#{&quot;student&quot;:&quot;' + login
            + '&quot;}" target="_blank">map</a>/'
            + '<a target="_blank" href="grade/' + COURSE + '/' + login + '?ticket=' + TICKET
            + '">grade</a>')

def analyze_STUDENT(self, data):
    """Used by checkpoint.py grading.py"""
    self.data = data
    self.login = data[0]
    self.active = data[1][0]
    self.teacher = data[1][1]
    self.room = data[1][2]
    room = self.room.split(',')
    self.checkpoint_time = data[1][3]
    # Show placed students only if
    #  * It is an exam session
    #  * or it is in a time span
    #    The default time span is NOW
    self.building = self.column = self.line = None
    if (not window.OPTIONS
        or OPTIONS.checkpoint
        or self.checkpoint_time >= ROOM.time_span[0]
            and self.checkpoint_time <= ROOM.time_span[1]
        ):
        if len(room) >= 3:
            self.building = room[0]
            self.column = int(room[1])
            self.line = int(room[2])
            self.version = room[3]
    self.blur = data[1][4]
    self.nr_questions_done = data[1][5] or 0
    self.hostname = data[1][6]
    self.bonus_time = data[1][7]
    self.grade = data[1][8]
    self.blur_time = data[1][9]
    self.feedback = data[1][10]
    self.fullscreen = data[1][11]
    self.remarks = data[1][12] or ''
    self.firstname = data[2]['fn'] or '?'
    self.surname = data[2]['sn'] or '?'
    self.mail = data[2]['mail'] or ''

try:
    if 'debug' in location.hash:
        def trace(*args):
            def stringify(obj):
                res = JSON.stringify(obj)
                if res[0] == '"':
                    res = res[1:-1]
                    if len(res) > 100:
                        res = res[:100] + '🛑'
                else:
                    res = obj
                return res
            print('🟢', *[stringify(i) for i in args])
    else:
        def trace(*_args):
            pass
except NameError:
    def trace(*_args):
        pass
