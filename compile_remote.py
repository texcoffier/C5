"""
Run the compilation and execution on a remote server
"""
class Session(Compile): # pylint: disable=too-many-instance-attributes
    """JavaScript compiler and evaluator"""
    execution_result = ''
    execution_returns = None
    socket = None
    connecting = False
    stop_after_compile = False
    run_tester_after_exec = False
    nr_errors = nr_warnings = 0
    stoped = False
    previous_source = ''
    files = [] # Content of remote created files
    default_options = {
            'compiler': 'g++', # or 'gcc'
            'compile_options': ['-Wall'], # -pedantic -pthread
            'ld_options': [],
            'allowed': [],
            'language': 'cpp',
            'extension': 'cpp',
            }

    def init(self):
        """Your own compiler init"""
        self.connect()

    def connect(self): # pylint: disable=too-many-statements
        """Connect to the remote compiler/executor with a WebSocket"""
        if not self.options.COURSE:
            return
        print('connect', self.connecting)
        if self.connecting or self.stoped:
            return
        # pylint: disable=eval-used
        course = self.options.COURSE
        url = self.options.SOCK + "/" + self.options.TICKET + "/" + course  # pylint: disable=unused-variable
        socket = eval('new WebSocket(url)')

        def event_message(event): # pylint: disable=too-many-branches
            data = JSON.parse(event.data) # pylint: disable=undefined-variable
            if data[0] == 'compiler':
                self.nr_errors = 0
                self.nr_warnings = 0
                self.run_after_compile()
                if self.options['compiler'] == 'cargo':
                    previous_line = ''
                    for line in data[1].split('\n'):
                        location = line.split(' --> src/main.rs:')
                        if len(location) == 2:
                            try:
                                line_nr, col_nr = location[1].split(':')
                                if previous_line.startswith('error'):
                                    self.post('error', [int(line_nr), int(col_nr)])
                                    self.nr_errors += 1
                                elif previous_line.startswith('warning'):
                                    self.post('warning', [int(line_nr), int(col_nr)])
                                    self.nr_warnings += 1
                                else:
                                    print('Bug:', previous_line)
                            except: # pylint: disable=bare-except
                                pass
                        previous_line = line
                else:
                    for line in data[1].split('\n'):
                        line = line.split(':')
                        if line[0][-4:] == '.cpp':
                            try:
                                line_nr = int(line[1])
                                char_nr = int(line[2])
                                if 'error' in line[3]:
                                    self.post('error', [line_nr, char_nr])
                                    self.nr_errors += 1
                                elif 'warning' in line[3]:
                                    self.post('warning', [line_nr, char_nr])
                                    self.nr_warnings += 1
                            except: # pylint: disable=bare-except
                                pass
                message = data[1]
                if 'Bravo, il' in message:
                    message = self.escape(message)
                else:
                    message = '<error ' + self.nr_errors + ' ' + self.nr_warnings + '>' + self.escape(message) + '</error>'
                self.post('compiler', message)

            elif data[0] in ('executor', 'return'):

                if data[0] == 'executor':
                    self.execution_result += data[1]
                else:
                    self.execution_returns += data[1]
                    self.files = data[2]
                if data[0] == 'return':
                    self.quest.tester_realtime_exit(self.phase, self.nr_input, data[1:])
                else:
                    if data[1] != '':
                        self.quest.tester_realtime_display(self.phase, self.nr_input, data[1])
                if self.phase != 0:
                    return
                self.post('executor', self.escape(data[1]))
                if '\002WAIT' in data[1]:
                    self.socket.send(JSON.stringify(['input', self.read_input(True)]))
                if data[0] == 'return':
                    self.post('state', "stopped")
                if self.options['compiler'] == 'coqc':
                    for err in data[1].split('File "./test.v", line ')[1:]:
                        self.post('error',
                            [int(err.split(' ')[0]),
                             int(err.split(', characters')[1].split('-')[0])+1
                            ])
                        self.nr_warnings += 1
                elif self.options['compiler'] == 'prolog':
                    for err in data[1].split('ERROR: user://1:')[1:]:
                        line, col = err.split(':')[:2]
                        self.post('error', [int(line) - 1 - 2*self.nr_warnings, int(col)])
                        self.nr_warnings += 1


            elif data[0] == 'input':
                try:
                    line = self.read_input()
                    self.socket.send(JSON.stringify(['input', line])) # pylint: disable=undefined-variable
                except ValueError:
                    self.socket.send(JSON.stringify(['kill', ''])) # pylint: disable=undefined-variable
            elif data[0] == 'indented':
                self.post('editor', data[1])
            elif data[0] == 'stop':
                self.post('stop', data[1])
                self.stoped = True
            elif data[0] == 'wait':
                self.post('wait', data[1])
        def event_open(_event):
            print('Socket opened')
            self.socket = socket
            self.connecting = False

        def event_error(event):
            print("Error", event)
            self.socket = None
            self.connecting = False
            self.post('state', "stopped")
            self.previous_source = ''
            self.post('state', "recompile")
            def reconnect():
                print('reconnect')
                self.connect()
            setTimeout(reconnect, 1000) # pylint: disable=undefined-variable

        socket.onopen = event_open
        socket.onmessage = event_message
        socket.onerror = event_error
        socket.onclose = event_error
        self.connecting = True

    def run_compiler(self, orig_source):
        """Compile, display errors and return the executable"""
        print('=== run compiler')
        if self.options['compiler'] == 'coqc':
            lines = orig_source.split('\n')
            updated = []
            allowed = False
            for i, line in enumerate(lines):
                s = line.strip()
                if s.startswith('Goal ') or s.startswith('Lemma ') or s.startswith('Theorem ') or s.startswith('Example '):
                    allowed = True
                if 'Qed.' in line or 'Admitted.' in line:
                    allowed = False
                if allowed and s[-1] == '.':
                    s += ' Compute "lInE ' + i + '". Show. Compute "dOnE". '
                updated.append(s)
            source = "Require Import Coq.Strings.String. Local Open Scope string_scope. " + '\n'.join(updated)
        else:
            source = orig_source
        try:
            if not self.socket:
                self.connect()
                def retry():
                    self.run_compiler(orig_source)
                setTimeout(retry, 1000)
                return eval("function _() {}") # pylint: disable=eval-used
            self.socket.send(JSON.stringify( # pylint: disable=undefined-variable
                ['compile', [
                    self.options.COURSE,
                    self.current_question,
                    self.options['compiler'],
                    self.options['compile_options'],
                    self.options['ld_options'],
                    self.options['allowed'],
                    source]]))
            return None
        except Error as err: # pylint: disable=undefined-variable
            self.post(
                'compiler',
                '<error>'
                + self.escape(err.name) + '\n' + self.escape(err.message)
                + '</error>')
            return eval("function _() {}") # pylint: disable=eval-used
    def run_executor(self):
        """Execute the compiled code"""
        print('=== run executor')
        if self.executable is True:
            self.execution_returns = ''
            return
        try:
            self.execution_returns = ''
            self.socket.send(JSON.stringify([ # pylint: disable=undefined-variable
                'run', [
                    self.options['filetree_in'],
                    self.options['filetree_out'],
                    self.options['max_time'],
                    self.options['max_data']
                    ]]))
        except Error as err: # pylint: disable=undefined-variable
            self.post(
                'executor', '<error>'
                + self.escape(err.name) + '\n'
                + self.escape(err.message) + '</error>')

    def run_indent(self, source):
        """Indent the source"""
        if self.options.language == 'lisp':
            indent = ''
            lines = []
            in_string = False
            for line in source.split('\n'):
                lines.append(indent + line.strip())
                for char in line:
                    if in_string:
                        if char == '"':
                            in_string = False
                    elif char == '(':
                        indent += '  '
                    elif char == ')':
                        indent = indent[:-2]
                    elif char == '"':
                        in_string = True
                    elif char == ';':
                        break
            self.post('editor', '\n'.join(lines))
            return
        if self.options.language == 'coq':
            # Do not indent
            self.post('editor', source)
            return
        self.socket.send(JSON.stringify(['indent', source]))
