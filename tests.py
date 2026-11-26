#!/usr/bin/python3
"""
Regression Test for C5
"""
# pylint: disable=line-too-long

import os
import sys
import time
import subprocess
import traceback
import contextlib
import glob
import requests
import urllib3
import selenium.webdriver
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.alert import Alert
import utilities

URL = "https://127.0.0.1:4301/"

BY_SELECTOR = selenium.webdriver.common.by.By.CSS_SELECTOR
BY_XPATH = selenium.webdriver.common.by.By.XPATH

urllib3.disable_warnings()

def retry(test, required=True, nbr=30, fail_hook=None):
    """Retry if test failure"""
    for _ in range(nbr):
        try:
            error = test()
            if not error:
                return
        except (selenium.common.exceptions.StaleElementReferenceException,
                selenium.common.exceptions.NoSuchElementException,
                TypeError):
            # Test failure because the page just update
            pass
        time.sleep(0.05)
    if required:
        if fail_hook:
            fail_hook()
        raise ValueError(error)
class Test:
    """Contruct an expression to test a string"""
    def run(self, value):
        """Returns True if the value match the expression"""
        raise ValueError(f'Abstract run on {self}')
    def __invert__(self):
        return Not(self)
    def __or__(self, other):
        return Or(self, other)
    def __and__(self, other):
        return And(self, other)
class Contains(Test):
    """text is expected inside"""
    def __init__(self, text):
        self.text = text
    def run(self, value):
        # if self.text not in value:
        #     print("\n=====", self.text)
        return self.text in value
    def __repr__(self):
        return f'Contains({repr(self.text)})'
class Count(Test):
    """text is expected nbr time inside"""
    def __init__(self, text, nbr):
        self.text = text
        self.nbr = nbr
    def run(self, value):
        return value.count(self.text) == self.nbr
    def __repr__(self):
        return f'Count({repr(self.text)},{self.nbr})'
class Equal(Contains):
    """The value must be equal"""
    def run(self, value):
        return self.text == value
    def __repr__(self):
        return f'Equal({repr(self.text)})'
class GreaterInt(Contains):
    """Boolean operator"""
    def run(self, value):
        return int(value) > int(self.text)
    def __repr__(self):
        return f'Greater({repr(self.text)})'

class Not(Test):
    """Boolean operator"""
    def __init__(self, test):
        self.test = test
    def run(self, value):
        return not self.test.run(value)
    def __repr__(self):
        return f'~{repr(self.test)}'
class Or(Test):
    """Boolean operator"""
    def __init__(self, test1, test2):
        self.test1 = test1
        self.test2 = test2
    def run(self, value):
        return self.test1.run(value) or self.test2.run(value)
    def __repr__(self):
        return f'Or({repr(self.test1)}, {repr(self.test2)})'
class And(Or):
    """Boolean operator"""
    def run(self, value):
        return self.test1.run(value) and self.test2.run(value)
    def __repr__(self):
        return f'And({repr(self.test1)}, {repr(self.test2)})'

def log(text):
    """Add one line par full test in the log file"""
    with open("LOGS/tests.log", "a", encoding='utf-8') as file:
        file.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")

def question(i):
    """Question selector"""
    return f'.index .questions:last-child > DIV:nth-child({i})'
class Tests: # pylint: disable=too-many-public-methods
    """Test for one browser"""
    ticket = None
    def __init__(self, the_driver):
        self.driver = the_driver

    def run(self):
        """Run the tests"""
        for course_name in ('COMPILE_REMOTE/test', 'COMPILE_JS/introduction', 'COMPILE_JS/example'):
            filename = f'{course_name}/session.cf'
            if os.path.exists(filename):
                with open(filename, 'rb') as file:
                    content = file.readlines()
            else:
                content = []
            with open(filename, 'wb') as file:
                for line in content:
                    if not line.startswith(b"('active_teacher_room"):
                        file.write(line)

        os.system('./127 restart') # Clear all server states

        self.driver.set_window_size(1024, 1024)
        for course_name in ('COMPILE_REMOTE/test', 'COMPILE_JS/introduction',
                'COMPILE_JS/example', 'COMPILE_REMOTE/tests_random',
                'COMPILE_REMOTE/tests_correction',
                'COMPILE_PYODIDE/tests_correction',
                ):
            course = utilities.CourseConfig(course_name)
            course.set_parameter('proctors', 'REGTESTS\n') # Marker for 'clean.py'
            if course_name == 'COMPILE_JS/example':
                course.set_parameter('start', '2099-01-01 00:00:01')
            else:
                course.set_parameter('start', '2000-01-01 00:00:01')
            course.set_parameter('stop', '2100-01-01 00:00:01')
            course.set_parameter('allow_ip_change', '0')
            course.set_parameter('graders', '')
            course.set_parameter('stop', '2100-01-01 00:00:01')
            course.set_parameter('checkpoint', '0')
            course.set_parameter('admins', '')
            course.set_parameter('feedback', 0)
            course.set_parameter('grading_done', 0)
            course.set_parameter('expected_students', ' \n \n ')
            course.set_parameter('sequential', 1)
            course.set_parameter('hide_before', 360)
            course.set_parameter('state', "Ready")
            course.set_parameter('coach_tip_level', 0)
            if course_name == 'COMPILE_REMOTE/test':
                course.set_parameter('automatic_compilation', 0)
            if os.path.exists(course_name + '/session.json'):
                os.unlink(course_name + '/session.json')
            if os.path.exists(course_name + '/journal.log'):
                os.unlink(course_name + '/journal.log')
            for i in glob.glob(course_name + '/LOGS/*/journal.log'):
                os.unlink(i)
            for i in glob.glob(course_name + '/LOGS/*/grades.log'):
                os.unlink(i)
            for i in glob.glob(course_name + '/MEDIA/*'):
                os.unlink(i)
        os.system('rm -r COMPILE_REMOTE/XXX* COMPILE_REMOTE/xxx*')
        self.update_config('student', 'anonyme_.*[0-9][0-9]$')

        start = time.time()
        self.wait_start()
        if 'screenshots' in sys.argv:
            self.screenshots()
            self.driver.close()
            return
        try:
            for test in (
                    self.test_before,
                    self.test_f9,
                    self.test_inputs,
                    self.test_auto_compile,
                    self.test_save_button,
                    self.test_copy_paste_allowed,
                    self.test_question_index,
                    self.test_master_change,
                    self.test_ticket_ttl,
                    self.test_editor,
                    self.test_history,
                    self.test_ip_change_c5,
                    self.test_ip_change_admin,
                    self.test_ip_change_grader,
                    self.test_exam,
                    self.test_source_edit,
                    self.test_many_inputs,
                    self.test_feedback, # Need test_ip_change_grader
                    self.test_results,
                    self.test_rename,
                    self.test_zip,
                    self.test_media,
                    self.test_completion,
                    self.test_manage_tree,
                    self.test_manage_import, # need manage_tree test done before
                    self.test_manage_reset,
                    self.test_comments,
                    self.test_bloc,
                    self.test_random,
                    self.test_auto_grading,
                    self.test_bad_scroll, # VERY very LONG test
                    # self.test_git, # No more working
                    ):
                print('*'*99)
                print(f'{self.driver.name.upper()} «{test.__func__.__name__}» {test.__doc__.strip()}')
                print('*'*99)
                try:
                    test()
                except: # pylint: disable=bare-except
                    if test in (self.test_many_inputs, self.test_inputs, self.test_manage_reset):
                        test()
                    else:
                        raise
                alert = self.get_alert()
                if alert:
                    raise ValueError(f"Unexpected alert: {alert.text}")
            self.driver.close()
            print(f'OK {self.driver.name.upper()} ({time.time()-start:.1f} secs)')
            log(f'OK {self.driver.name.upper()} ({time.time()-start:.1f} secs)')
        except selenium.common.exceptions.WebDriverException:
            print(f'DEADDRIVER {self.driver.name.upper()} ({time.time()-start:.1f} secs) {test}')
            log(f'DEADDRIVER {self.driver.name.upper()} ({time.time()-start:.1f} secs) {test}')
            if 'Failed to decode response from marionette' not in traceback.format_exc():
                raise

    def debug(self):
        """Called many time so any debugging check can be done"""
        return
        # with open('LOGS/compile_server', 'rb') as file:
        #     if b"SyntaxError: unmatched ')'" in file.read():
        #         debug_stop
    @staticmethod
    def update_config(key, value):
        """Update the configuration by running action."""
        with open('c5.cf', 'a', encoding='utf-8') as file:
            file.write(f'{(key, value)}\n')
    def make_me_admin(self):
        """Make admin the current login"""
        print(f'\t{self.ticket} become admin')
        self.update_config('masters', utilities.CONFIG.masters + ['anonyme_' + self.ticket])
        self.goto('config/reload')
        self.check_alert(required=False, nbr=2)
        time.sleep(0.1)
    def clean_up_admin(self):
        """Remove all anonymous logins from admin list"""
        print(f'\t{self.ticket} clean admin')
        self.update_config('ticket_ttl', 86400)
        self.update_config('masters', utilities.CONFIG.masters)
        self.goto('config/reload')
    def make_me_root(self):
        """Make root the current login"""
        self.update_config('roots', utilities.CONFIG.roots + ['anonyme_' + self.ticket])
        self.goto('config/reload')
        self.check_alert(required=False, nbr=2)
        self.check('BODY', {'textContent': Contains('done')})
    def clean_up_root(self):
        """Remove all anonymous logins from admin list"""
        self.update_config('ticket_ttl', 86400)
        self.update_config('roots', utilities.CONFIG.roots)
        self.goto('config/reload')
        self.check('BODY', {'textContent': Contains('done')})
    @contextlib.contextmanager
    def admin_rights(self):
        """Take temporarely the admin rights"""
        try:
            self.make_me_admin()
            time.sleep(0.1)
            yield
        finally:
            self.clean_up_admin()
    @contextlib.contextmanager
    def root_rights(self):
        """Take temporarely the root rights"""
        try:
            self.make_me_root()
            yield
        finally:
            self.clean_up_root()
    def select_all(self, path='.editor'):
        """Select the full editor content"""
        if path == '.editor':
            self.click('.editor')
        else:
            self.move_cursor(path, 10, 10)
        self.control('a')
        self.control('c')
    def control(self, char, quiet=False):
        """Send a control character"""
        if not quiet:
            print(f'\tCTRL+{char}')
        action = selenium.webdriver.ActionChains(self.driver)
        action.key_down(Keys.CONTROL)
        action.key_down(char)
        action.key_up(char)
        action.key_up(Keys.CONTROL)
        action.perform()
    def goto(self, url):
        """Load page"""
        print('\tGOTO', url, self.ticket)
        # This line is here to not display the confirming Leave Page popup
        # because Selenium can manage it properly:
        # It says there is a popup by deny dismissing it (sometime randomly)
        self.driver.execute_script("GRADING = true")
        if '#' in url:
            url, hash = url.split('#')
            self.driver.get(f"{URL}{url}?ticket={self.ticket}#{hash}")
        else:
            self.driver.get(f"{URL}{url}?ticket={self.ticket}")
        self.debug()
    @contextlib.contextmanager
    def change_ip(self):
        """Change the session IP and so break it"""
        try:
            print("\tSESSION IP CHANGE")
            self.driver.execute_script(f"""
            var t = document.createElement('SCRIPT');
            t.src = '{URL}debug/change_session_ip?ticket={self.ticket}';
            t.onload = function() {{ document.body.className = 'done' }}
            document.body.appendChild(t);
            """)
            self.check('BODY', {'className': Contains('done')})
            yield
        finally:
            print("\tSESSION IP RESTORE")
            self.wait_start()
    def wait_start(self):
        """Wait the server start"""
        def check():
            try:
                self.goto('')
                self.ticket = self.driver.current_url.split('?ticket=')[1]
                return None
            except selenium.common.exceptions.UnexpectedAlertPresentException:
                print('\tDISMISS UNEXPECTED ALERT !!!')
                try:
                    Alert(self.driver).dismiss()
                except selenium.common.exceptions.NoAlertPresentException:
                    print('\tSelenium bug !!!')
                return None
            except selenium.common.exceptions.WebDriverException:
                return "Server connection is impossible"
        retry(check)
    def check(self, path, checks={}, expected=1, nbr=30, quiet=False): # pylint: disable=dangerous-default-value
        """Check"""
        if not quiet:
            print('\tCHECK', path, checks, expected, end=' ')
        def get_errors():
            if not quiet:
                print('*', end='', flush=True)
            elements = self.driver.find_elements(BY_SELECTOR, path)
            if len(elements) != expected:
                return f'Expected {expected} elements with the path «{path}» found {len(elements)}'
            if len(elements) == 1:
                element = elements[0]
                try:
                    self.move_to_element(element)
                    for attr, check in checks.items():
                        if attr.startswith('..'):
                            obj = element.find_element(BY_XPATH, '..')
                            attr = attr[2:]
                        else:
                            obj = element
                        if not check.run(obj.get_attribute(attr)):
                            return f'«{path}.{attr}» = «{element.get_attribute(attr)}» {check}'
                except selenium.common.exceptions.WebDriverException:
                    return f"Element «{path}» deleted just after getting it"
                get_errors.element = element
            return None
        get_errors.element = None
        retry(get_errors, nbr=nbr)
        if not quiet:
            print()
        self.debug()
        return get_errors.element
    def get_alert(self):
        """Return the alert or None"""
        alert = Alert(self.driver)
        try:
            alert.text # pylint: disable=pointless-statement
            return alert
        except selenium.common.exceptions.NoAlertPresentException:
            pass
        return
    def check_alert(self, contains='', accept=True, required=True, nbr=20, keys=None):
        """Check if an alert is on screen and accept or cancel it"""
        def check():
            print(f'\tALERT Contains=«{contains}» Accept=«{accept}»')
            alert = self.get_alert()
            if alert:
                try:
                    if contains in alert.text:
                        if accept:
                            if keys:
                                alert.send_keys(keys)
                            alert.accept()
                        else:
                            alert.dismiss()
                        return None
                    return f'The alert does not contains «{contains}» but «{alert.text}'
                except selenium.common.exceptions.NoAlertPresentException:
                    return 'No alert on screen'
                except selenium.common.exceptions.WebDriverException:
                    return 'No alert on screen'
            return 'No alert on screen'
        retry(check, required, nbr=nbr)
    def check_dialog(self, contains='', accept=True, required=True, nbr=20):
        """Check if an alert is on screen and accept or cancel it"""
        def check():
            print(f'\tDIALOG Contains=«{contains}» Accept=«{accept}»')
            try:
                alert = self.check('DIALOG', nbr=1)
            except ValueError:
                return 'No dialog on screen'
            if not alert:
                return 'No dialog on screen'
            content = alert.get_attribute('innerHTML')
            if contains in content:
                if accept:
                    self.click('#popup_ok')
                else:
                    self.click('#popup_cancel')
                return None
            return f'The dialog does not contains «{contains}» but «{content}'
        retry(check, required, nbr=nbr)
    def load_page(self, url):
        """Load page and clear popup"""
        self.goto(url)
        self.check_alert(required=False, nbr=10)
        self.check_dialog(required=False, nbr=2, accept=False)
        try:
            self.click('.question H2') # Hide popup
        except selenium.common.exceptions.ElementClickInterceptedException:
            self.click('.question H2') # Hide popup
        self.check_dialog(required=False, nbr=2, accept=False)
    def move_to_element(self, element):
        """Make the element visible on screen in order to click on it"""
        self.driver.execute_script("arguments[0].scrollIntoView();", element)
    def wait_save(self):
        """Wait the source save"""
        self.check('.save_button[state="ok"]')
        self.check('.save_history OPTION:first-child', {'innerText': Not(Equal('Non sauvegardé'))})

    def move_cursor(self, path, relative_x=0, relative_y=0):
        """Set the cursor at the position and click"""
        if path == '.editor':
            path = '.layered'
        element = self.driver.find_elements(BY_SELECTOR, path)[0]
        self.move_to_element(element)
        action = selenium.webdriver.ActionChains(self.driver)
        action.move_to_element_with_offset(element, relative_x, relative_y)
        action.click()
        action.perform()
        if path == '.layered':
            return self.driver.find_elements(BY_SELECTOR, '.editor')[0]
        return element

    def f9(self):
        """Sometime firefox does not display compilation correctly,
        it must be displayed multiple time"""
        for _ in range(4):
            time.sleep(0.2)
            self.check('.editor').send_keys(Keys.F9)
            time.sleep(0.2)
            try:
                self.check('.executor', {'textContent': Count('Exécution', 1)})
                time.sleep(0.2)
                self.check('.executor', {'textContent': Count('Exécution', 1)})
                return # It is fine
            except ValueError:
                pass
        raise ValueError('F9 does not works')

    def test_f9(self):
        """Check if F9 launch compilation"""
        self.load_page('=REMOTE=test')
        self.check('.compiler', {'innerText': Contains('Bravo')})
        self.check('.executor', {'textContent': Contains('Exécution')})
        self.move_cursor('.editor').click()
        time.sleep(1)
        self.check('.editor').send_keys('\n/**/')
        self.f9()
        self.check('.compiler', {'innerText': Contains('Bravo')})

    def test_inputs(self):
        """Tests inputs"""
        self.load_page('=REMOTE=test')
        time.sleep(2)
        self.move_cursor('.editor').click()
        self.f9()
        self.check('.compiler', {'innerText': Contains('Bravo')})

        self.check('.executor BUTTON:nth-child(4)', nbr=200)
        self.check('.executor INPUT:nth-child(3)').send_keys('8')
        time.sleep(0.1)
        self.check('.executor INPUT:nth-child(3)').send_keys(Keys.ENTER)
        self.check('.executor INPUT:nth-child(3)', {'value': Equal('8')})
        self.check('.executor', {'innerHTML': Contains('symbole')}, nbr=200)

        # Modify source code, INPUT is auto filled.
        self.move_cursor('.editor')
        recompile_done = False
        self.move_cursor('.editor')
        time.sleep(0.4)
        self.check('.editor').send_keys('\n/**/\n\n')
        self.f9()
        self.check('.compiler', {'innerText': Contains('Bravo')})
        self.check('.executor INPUT:nth-child(3)', {'value': Equal('8')})
        self.check('.executor', {'innerHTML': Contains('symbole')})

        # Fill second input
        time.sleep(0.6)
        self.check('.executor INPUT:nth-child(7)')
        time.sleep(0.1)
        self.check('.executor INPUT:nth-child(7)').send_keys('*')
        self.check('.executor INPUT:nth-child(7)').send_keys(Keys.ENTER)
        self.check('.executor INPUT:nth-child(7)', {'value': Equal('*')}, nbr=60)
        self.check('.executor', {'innerHTML': Contains('·············***************············')}, nbr=60)

        # Change first input
        self.check('.executor INPUT:nth-child(3)').send_keys(Keys.BACKSPACE)
        self.check('.executor INPUT:nth-child(3)').send_keys('1')
        self.check('.executor INPUT:nth-child(3)').send_keys(Keys.ENTER)
        self.check('.executor', {'innerHTML': Contains('····················*···················')})
    def test_auto_compile(self):
        """Tests automatic recompilation"""
        self.load_page('=JS=introduction')
        time.sleep(1)
        self.move_cursor('.editor')
        editor = self.check('.editor')
        editor.send_keys('\n')
        self.control_z_point(editor)
        editor.send_keys('§')
        self.check('.compiler', {'innerHTML': Contains('illegal') | Contains('Invalid')})
        assert self.driver.execute_script('return ccccc.cursor_position') == 126
        self.move_cursor('.editor') # Firefox want this
        self.control_z_point(editor)
        editor.send_keys(Keys.BACKSPACE)
        self.check('.compiler', {'innerHTML': Contains('sans')})
        assert self.driver.execute_script('return ccccc.cursor_position') == 125

        editor.send_keys(Keys.F9)
        editor.send_keys('print("Hello")')
        time.sleep(0.3) # Wait a recompile that must not happen
        self.check('.executor', {'innerHTML': ~Contains('Hello')})
        editor.send_keys(Keys.F9)
        self.check('.executor', {'innerHTML': Contains('Hello')})
        assert self.driver.execute_script('return ccccc.cursor_position') == 139

        # Disable compilation by clicking
        self.click('.compiler LABEL')
        self.move_cursor('.editor')
        self.check('.editor').send_keys('§')
        self.control_z_point(editor)
        assert self.driver.execute_script('return ccccc.cursor_position') == 140
        time.sleep(0.3) # Wait a recompile that must not happen
        self.check('.compiler', {'innerHTML': Contains('sans')})
        self.click('.compiler LABEL')
        self.check('.compiler', {'innerHTML': Contains('illegal') | Contains('Invalid')})
    def goto_initial_version(self):
        """Returns to the initial version"""
        # print(self.check('.save_history').get_attribute('innerHTML'))
        time.sleep(0.1)
        self.click('.save_history OPTION:last-child')
        time.sleep(0.2)
    def test_save_button(self):
        """Test save button"""
        self.load_page('=JS=introduction')
        self.move_cursor('.editor', 4, 4)
        self.check('.editor', {'innerHTML': Contains('§')}) # Previous test
        self.goto_initial_version()
        self.check('.editor', {'innerHTML': ~Contains('§')})
        time.sleep(1)
        self.move_cursor('.editor', 4, 4)
        self.check('.editor').send_keys('§')
        self.check('.editor', {'innerHTML': Contains('§')})
        self.click('.save_button')
        self.wait_save()
        self.load_page('=JS=introduction')
        self.check('.editor', {'innerHTML': Contains('§')})
        time.sleep(1)
        self.move_cursor('.editor', 4, 4)
        self.check('.editor').send_keys('¤')
        self.check('.editor', {'innerHTML': Contains('§¤')})
        self.control('s')
        self.wait_save()
        self.load_page('=JS=introduction')
        self.check('.editor', {'innerHTML': Contains('§¤')})
        self.move_cursor('.editor')
        self.control(Keys.END)
        for _ in range(6):
            self.check('.editor').send_keys(Keys.BACKSPACE)
        self.click('.save_button')
        self.load_page('=JS=introduction')
        self.check('.editor', {'innerHTML': ~Contains('§')})

    def test_copy_paste_allowed(self):
        """Test a working copy paste"""
        self.load_page('=JS=introduction')
        self.goto_initial_version()
        self.move_cursor('.editor')
        self.click('.editor')
        self.select_all()
        self.control('v')
        self.control('v')
        self.check('.executor', {'innerText': Contains('court\n\nJe')})
    def test_question_index(self):
        """Test question index"""
        self.load_page('=JS=introduction')
        self.goto_initial_version()
        # Try to click on the next question
        self.click(question(4)) # Will fail
        self.check('.editor', {'innerText': Contains('court') & ~Contains('long')})

        self.check(question(3), {'innerText': Contains('1'), 'className': Equal('current possible')})
        self.check(question(4), {'innerText': Contains('2'), 'className': Equal('')})
        self.check(question(5), {'innerText': Contains('3'), 'className': Equal('')})
        self.select_all()
        time.sleep(0.1)

        try:
            self.check('.editor').send_keys("print('Je suis un texte super long')") # Good answer
            self.check_dialog(contains=' !')
            self.check(question(3), {'innerText': Contains('1'), 'className': Equal('good')})
            self.check(question(4), {'innerText': Contains('2'), 'className': Equal('current possible')})
            self.check(question(5), {'innerText': Contains('3'), 'className': Equal('')})
            self.check('.question', {'innerText': Contains('la_chose_a_afficher')})

            # Returns to the first question
            self.click(question(3))
            self.check('.editor', {'innerText': Contains('long')})
            self.check(question(3), {'innerText': Contains('1'), 'className': Equal('current good')})
            self.check(question(4), {'innerText': Contains('2'), 'className': Equal('possible')})
            self.check(question(5), {'innerText': Contains('3'), 'className': Equal('')})
        finally:
            self.wait_save()
            self.click('OPTION:last-child') # Returns to the original text
            self.check('.editor').send_keys(' ')
            self.click('.save_button')
    def test_master_change(self):
        """Test add and remove master"""
        with self.root_rights():
            time.sleep(0.1)
            self.goto('adm/root')
            self.check('.add_master').send_keys('john.doe')
            self.check('.add_master').send_keys(Keys.ENTER)
            self.check('#more', {'innerText': Contains('Master add «john.doe»')})
            time.sleep(1) # Skip animation
            self.click('#more')
            self.click("BUTTON.del_master_john_doe")
            self.check('#more', {'innerText': Contains('Master del «john.doe»')})
    def test_ticket_ttl(self):
        """Test TTL change"""
        to_delete = "TICKETS/TO_DELETE"
        to_keep = "TICKETS/TO_KEEP"
        ttl = 123456
        with open(to_delete, "w", encoding='utf-8') as file:
            file.write(f"('1.1.1.1', 'Browser', 'john.doe', {time.time() - ttl - 60})")
        with open(to_keep, "w", encoding='utf-8') as file:
            file.write(f"('1.1.1.1', 'Browser', 'john.doe', {time.time() - ttl + 60})")

        with self.root_rights():
            self.goto('adm/root')
            self.select_all('.ticket_ttl')
            self.check('.ticket_ttl').click()
            self.check('.ticket_ttl').send_keys('X')
            self.check('.ticket_ttl').send_keys(Keys.ENTER)
            self.check('#more', {'innerText': Contains('Invalid')})
            self.select_all('.ticket_ttl')
            self.check('.ticket_ttl').send_keys(str(ttl))
            self.check('.ticket_ttl').send_keys(Keys.ENTER)
            time.sleep(0.1)
            self.check('#more', {'innerText': Contains(f'to {ttl} seconds')})

    def control_z_point(self, editor):
        time.sleep(0.5)
        p = self.driver.execute_script('return ccccc.cursor_position')
        editor.send_keys('☻')
        for _ in range(20):
            if self.driver.execute_script('return ccccc.cursor_position') == p+1:
                break
            time.sleep(0.01)
        else:
            raise ValueError("control_z_point bug\n" + editor.get_attribute('innerText'))
        t = int(time.time())
        editor.send_keys(Keys.BACKSPACE)
        for _ in range(20):
            if self.driver.execute_script('return ccccc.cursor_position') == p:
                break
            time.sleep(0.01)
        else:
            raise ValueError("control_z_point bug2\n" + editor.get_attribute('innerText'))
        while int(time.time()) == t: # Make sure that Ctrl+Z will jump here
            time.sleep(0.1)

    def test_editor_real(self):
        self.ticket += '0'
        for i in ('COMPILE_JS/introduction/LOGS', f'COMPILE_JS/introduction/LOGS/anonyme_{self.ticket}'):
            if not os.path.exists(i):
                os.mkdir(i)

        with open(f'COMPILE_JS/introduction/LOGS/anonyme_{self.ticket}/journal.log', 'wb') as file:
            file.write(
                b'T1781076908\nOanonyme_17810769071 127.0.0.1 0\nT1781076908\nQ0\nd\x00// Lisez la consigne indiqu\xc3\xa9e \xc3\xa0 gauche.\x00\x00// Le programme que vous devez modifier :\x00\x00print("Je suis un texte super court");\x00\x00\nT1781076910\nP125\nI\x00\nT1781076912\nP125\nI\xe2\x98\xbb\nP125\nD1\nT1781076913\nI\xc2\xa7\nT1781076914\nI\xe2\x98\xbb\nT1781076915\nP126\nD1\nP125\nD1\nIprint("Hello")\nT1781076916\nI\xc2\xa7\nT1781076917\nI\xe2\x98\xbb\nP140\nD1\nT1781076918\n'
                )
        self.load_page('=JS=introduction')
        self.click(question(3)) # Returns to the first question
        self.goto_initial_version()
        retry(lambda: self.driver.execute_script('return ccccc.cursor_position') != 0)
        self.check('.overlay', {'innerHTML': ~Contains('§')})
        for _ in range(10):
            self.control('y')
            try:
                self.check('.overlay', {'innerHTML': Contains('§')}, nbr=5)
                break
            except ValueError:
                pass
        else:
            raise ValueError('Ctrl+Y not working')
        assert self.driver.execute_script('return ccccc.cursor_position') == 126
        for _ in range(2):
            self.control('z')
            try:
                self.check('.overlay', {'innerHTML': ~Contains('§')}, nbr=5)
                break
            except ValueError:
                pass
        else:
            raise ValueError('Ctrl+Z not working')
        retry(lambda: self.driver.execute_script('return ccccc.cursor_position') != 125)
        #for line in sys.stdin:
        #    try:
        #        self.click(question(int(line.strip())))
        #    except:
        #        pass
        editor = self.move_cursor('.editor')
        editor.click()
        time.sleep(1)
        def ctrlz():
            a = self.driver.execute_script('return ccccc.cursor_position')
            self.control('z')
            for _ in range(100):
                if self.driver.execute_script('return ccccc.cursor_position') != a:
                    break
                time.sleep(0.01)
            # Sometime a control Z point is inserted because of a time-second change
            # if '☻' in editor.get_attribute('textContent'):
            #     self.control('z')

        assert self.driver.execute_script('return ccccc.cursor_position') == 125
        self.control(Keys.HOME)
        retry(lambda: self.driver.execute_script('return ccccc.cursor_position') != 0)
        self.control_z_point(editor)
        editor.send_keys('A')
        self.check('.overlay', {'innerHTML': Contains('A\n<span class="hljs-comment">// Lisez')})
        ctrlz()
        self.check('.overlay', {'innerHTML': ~Contains('A')})
        self.control_z_point(editor)
        editor.send_keys(Keys.ARROW_DOWN) # Second line
        editor.send_keys('B')
        self.check('.overlay', {'innerHTML': Contains('\nB<span class="hljs-comment">// Lisez')})
        ctrlz()
        self.check('.overlay', {'innerHTML': ~Contains('B')})
        editor.send_keys(Keys.ARROW_DOWN) # Second line
        editor.send_keys(Keys.ARROW_RIGHT) # Second line second char
        self.control_z_point(editor)
        editor.send_keys('C')
        self.check('.overlay', {'innerHTML': Contains('\n/C/ <span class="hljs-title class_">Lisez')})
        ctrlz()
        self.check('.overlay', {'innerHTML': ~Contains('C')})
        editor.send_keys(Keys.END) # Second line second char
        self.control_z_point(editor)
        editor.send_keys('D')
        self.check('.overlay', {'innerHTML': Contains('\n<span class="hljs-comment">// Lisez la consigne indiquée à gauche.D</span>\n\n')})
        ctrlz()
        self.check('.overlay', {'innerHTML': ~Contains('D')})
        self.control(Keys.END)
        time.sleep(0.2)
        editor.send_keys('/')
        time.sleep(0.2)
        editor.send_keys(Keys.ENTER)
        self.check('.overlay', {'innerHTML': Contains(');\n\n/\n')})
        editor.send_keys('/')
        self.check('.overlay', {'innerHTML': Contains(');\n\n/\n/\n')})
    def test_editor(self):
        """Test editor line insert"""
        for i in range(20):
            try:
                print("Try number", i+1)
                self.test_editor_real()
                break
            except: # pylint: disable=bare-except
                print()
        else:
            self.test_editor_real()
    def test_many_inputs(self):
        """Test IP change in grader editor"""
        nbr = 5
        self.goto('=REMOTE=test')
        # self.check_dialog(contains='', accept=True, required=False, nbr=2)
        time.sleep(2)
        editor = self.move_cursor('.editor')
        editor.click()
        self.control('a')
        editor.send_keys('''
using namespace std;
#include <iostream>
int main()
{int v, sum = 0 ;for(int i = 0 ; i < '''+str(nbr)+'''; i++ ) { cout << i << endl ; cin >> v ; sum += v ; }return sum ;}''')
        self.f9()
        for i in range(nbr):
            self.check(f'.executor DIV:nth-child({4*i+2})', {'textContent': Equal(str(i)+'\n')})
            time.sleep(0.1)
            element = self.click(f'.executor INPUT:nth-child({4*i+3})')
            time.sleep(0.2)
            element.send_keys('1')
            time.sleep(0.1)
            element.send_keys(Keys.ENTER)
        self.check('.executor', {'textContent': Contains('cution = ' + str(nbr))})
    def test_before(self):
        """Goto exam before opening"""
        self.goto('=JS=example')
        self.check('BODY', {'innerHTML': Contains(utilities.CONFIG.config['messages']['pending'])
                          & Contains('SN') & Contains('Fn')})

    def save_file(self, name=None, use_enter=False):
        """Set the name of the saved file"""
        self.control('s')
        time.sleep(0.2)
        self.check('#popup_input').click()
        if name:
            self.check('#popup_input').send_keys(name)
        if use_enter:
            self.check('#popup_input').send_keys(Keys.ENTER)
        else:
            self.click('#popup_ok')

    def test_history(self): # pylint: disable=too-many-statements
        """Test history managing and TAGs"""
        self.load_page('=TEXT=demo')
        self.check('.save_history', {'length': Equal('2')})
        editor = self.move_cursor('.editor')
        # self.check('.editor', {'textContent': Contains('Bravo')})
        editor.send_keys('univers vie')
        self.check_dialog(accept=True, required=True) # Ok to congratulation
        # We are now automaticaly on the second question
        self.check('.save_history', {'length': Equal('2')})
        time.sleep(1) # Really needed
        self.click(question(3)) # Returns to the first question
        self.check('.save_history', {'length': Equal('2')}) # Has been saved

        # Tag the good anwser on first question
        self.save_file('A')
        self.check('.save_history', {'innerHTML': Contains('>1A<') & Contains('<option>Vers')})

        # Change the answer and then change the question without saving
        editor.send_keys(' every')
        # self.check('.save_history', {'innerHTML': Contains('>Non')}, nbr=300)
        # time.sleep(0.2)
        self.save_file()

        self.click(question(4)) # goto the second question
        self.wait_save() # No save needed
        self.check('.save_history', {'length': Equal('2')}) # Only initial version
        self.click(question(3)) # Returns to the first question
        self.check('.save_history', {'length': Equal('4')}) # A new save !
        self.save_file('B', use_enter=True)
        self.check('.save_history', {'length': Equal('5')}, nbr=200)
        self.check('.save_history', {'innerHTML': Contains('>1A<') & Contains('>3B<') & Contains('<option>Vers')})
        self.save_file(use_enter=True)
        self.wait_save()

        # Goto in the past (A) and change question: no saving done
        self.click('.save_history OPTION:nth-child(3)')
        self.click(question(4)) # Returns to the second question
        self.check('.editor', {'textContent': Contains('Bravo')})
        self.click(question(3)) # Returns to the first question
        self.check('.save_history', {'length': Equal('6')}, nbr=200)

        # Goto in the past (A) modify and change question: saving done
        self.click('.save_history OPTION:nth-child(5)')
        editor.click()
        editor.send_keys(' thing')
        # self.check('.save_history', {'innerHTML': Contains('>Non')}, nbr=200)
        self.click(question(4)) # Returns to the second question
        self.click(question(3)) # Returns to the first question
        self.check('.save_history', {'length': Equal('6')})
        # self.check('.save_history', {'value': Equal("Non sauvegardé")})

        # Tag the new save
        self.save_file('C', use_enter=True)
        self.wait_save()
        time.sleep(0.1)
        self.check('.save_history', {'length': Equal('7')})
        self.check('.save_history', {'innerHTML': Contains('>1A<') & Contains('>3B<')
            & Contains('>5C<') & Contains('<option>Vers')})

        # Navigate in history and change question
        self.click('.save_history OPTION:nth-child(5)')
        self.click('.save_history OPTION:nth-child(4)')
        self.click('.save_history OPTION:nth-child(3)')
        self.click('.save_history OPTION:nth-child(2)')
        # self.check('.save_history', {'value': Equal("C")})
        self.click(question(4)) # Returns to the second question
        self.click(question(3)) # Returns to the first question
        self.check('.save_history', {'length': Equal('7')})
        # self.check('.save_history', {'value': Equal("C")})
        self.goto('')
        time.sleep(0.1)
        self.check_alert(accept=True, required=False, nbr=10)
    def test_ip_change_c5(self):
        """Test IP change on C5 admin"""
        with self.root_rights():
            self.goto('')
            self.check('.add_author').click()
            self.check('.add_author').send_keys('titi')
            self.check('.add_author').send_keys(Keys.ENTER)
            time.sleep(0.1)
            self.check('#more', {'innerText': Contains('Author add «titi»')})
            self.click('.del_author_titi')
            time.sleep(0.1)
            self.check('#more', {'innerText': Contains('Author del «titi»')})
            with self.change_ip():
                self.check('.add_author').send_keys('titi')
                self.check('.add_author').send_keys(Keys.ENTER)
                try:
                    self.check('BODY', {'innerText': Contains('session a expiré')})
                except ValueError:
                    time.sleep(10000)
    def test_ip_change_admin(self):
        """Test IP change on admin"""
        with self.admin_rights():
            self.goto('adm/session/JS=example')
            self.click('#Access')
            self.check('#admins').send_keys('titi')
            self.click('#creator')
            self.check('#admins', {'className': Contains('changed')})
            self.click('#admins')
            self.control('a')
            self.check('#admins').send_keys(Keys.BACKSPACE)
            self.click('#creator')
            self.check('#admins', {'className': Equal('')})
            self.click('#Config')
            self.check('#allow_ip_change', {'..className': Equal(''), 'checked': Equal(None)}).click()
            self.check('#allow_ip_change', {'..className': Contains('changed'), 'checked': Equal('true')}, nbr=200)
            self.click('#allow_ip_change')
            self.check('#allow_ip_change', {'..className': Equal('')}, nbr=200)
            with self.change_ip():
                self.click('#allow_ip_change')
                time.sleep(0.1)
                self.check('#allow_ip_change', {'..className': Equal('wait_answer')})
    def test_ip_change_grader(self):
        """Test IP change in grader editor"""
        self.goto('=REMOTE=test')
        self.check('.save_button', {'state': Equal('ok')})
        self.check_dialog(contains='', accept=True, required=False, nbr=2)
        self.move_cursor('.editor')
        self.check('.editor').send_keys('/**/')
        self.check('.save_button', {'state': Equal('ok')}).click()
        self.check('#popup_input').send_keys(Keys.ENTER)
        student = f'anonyme_{self.ticket}'
        self.ticket = None
        self.goto('')
        self.check_alert(accept=True, required=False, nbr=10)
        self.wait_start()
        self.goto(f'grade/REMOTE=test/{student}')
        self.check('BODY', {'innerText': Contains('surveillez pas')})
        with self.admin_rights():
            # admin is allowed to grade
            # self.goto(f'grade/REMOTE=test/{student}')
            # self.check_alert('pas autorisé à noter', accept=True, required=True)

            self.goto('adm/session/REMOTE=test')
            self.click('#state OPTION[value="Grade"]')
            self.click('#Access')
            self.move_cursor('#graders')
            self.control('a')
            self.check('#graders').send_keys(f'\nanonyme_{self.ticket}')
            self.click('#creator')
            self.check('#graders', {'className': Contains('changed')})

            self.click('#Grading')
            self.move_cursor('#notation')
            self.control('a')
            self.check('#notation').send_keys(f'{student}\na {{A:0,1,2}}\nb {{B:0.1,0.2,0.3}}\n')
            self.click('#Access')
            self.click('#Grading')
            self.check('#notation', {'className': Contains('changed')})

            self.goto(f'grade/REMOTE=test/{student}')
            try:
                self.check('[g="1"]:nth-child(2)',
                    {'className': Contains('grade_unselected') & Contains('grade_undefined')}).click()
            except selenium.common.exceptions.StaleElementReferenceException:
                # Retry
                self.check('[g="1"]:nth-child(2)',
                    {'className': Contains('grade_unselected') & Contains('grade_undefined')}).click()

            self.check('[g="1"]:nth-child(2)',
                {'className': Contains('grade_selected')})

    def test_comments(self):
        """Test comments in grader editor"""
        for dirname in ('COMPILE_REMOTE/test/LOGS', 'COMPILE_REMOTE/test/LOGS/xxx'):
            try:
                os.mkdir(dirname)
            except FileExistsError:
                pass
        with open('COMPILE_REMOTE/test/LOGS/xxx/journal.log', 'wb') as file:
            file.write(
                b'T1763742492\n'
                b'Oxxx 127.0.0.1 0\n'
                b'Q0\n'
                b'I'
                b'LineLineLineLineLineLineLineLineLineLine 1\x00'
                b'LineLineLineLineLineLineLineLineLineLine 2\x00'
                b'LineLineLineLineLineLineLineLineLineLine 3\x00'
                b'LineLineLineLineLineLineLineLineLineLine 4\x00'
                b'LineLineLineLineLineLineLineLineLineLine 5\x00'
                b'\n'
            )
        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#state OPTION[value="Grade"]')
            self.click('#Access')
            self.move_cursor('#graders')
            self.control('a')
            self.check('#graders').send_keys(f'\nanonyme_{self.ticket}')
            self.check('#proctors').click()

            self.goto('grade/REMOTE=test/xxx')
            self.check('.save_history', {'style': Contains('rgb(255, 0, 0)')})
            self.check('#popup_ok').click()
            editor = self.click('.editor')

            # Create a comment
            time.sleep(0.5)
            width = int(editor.get_attribute('offsetWidth'))
            height = int(editor.get_attribute('offsetHeight'))
            for x, y in ((-width//2 + 2, -height//2 + 2), (3, 3)):
                try:
                    action = selenium.webdriver.ActionChains(self.driver)
                    action.move_to_element_with_offset(editor, x, y)
                    action.click_and_hold()
                    action.move_by_offset(20, 0)
                    action.release()
                    action.perform()
                    break # It is fine, do not try at another position.
                except selenium.common.exceptions.MoveTargetOutOfBoundsException:
                    pass

            self.check('.bubble_target', {'style': Contains('calc(2.0') & Contains('width: 18')})
            # self.click('.bubble_content > TEXTAREA')
            self.check('.bubble_content > TEXTAREA').send_keys('A comment\nDone')
            editor.click()
            time.sleep(0.2)
            with open('COMPILE_REMOTE/test/LOGS/xxx/journal.log', 'rb') as file:
                content = file.read()
                assert b'\nb+' in content
                assert b' 0 3 0 0 30 2.3 \n' in content
                assert b'\nbC0 A comment\x00Done\n' in content

            # Move a comment

            header = self.check('.bubble_content > DIV')
            action = selenium.webdriver.ActionChains(self.driver)
            action.move_to_element(header)
            action.move_by_offset(-10, 0)
            action.click_and_hold()
            action.move_by_offset(20, 20)
            action.release()
            action.perform()
            time.sleep(0.2)
            with open('COMPILE_REMOTE/test/LOGS/xxx/journal.log', 'rb') as file:
                content = file.read()
                assert b'\nbP0 1.50 3.25\n' in content or b'\nbP0 1.50 3.24\n'

            # Change comment

            self.check('.bubble_content > TEXTAREA').send_keys('*')
            editor.click()
            time.sleep(0.2)
            with open('COMPILE_REMOTE/test/LOGS/xxx/journal.log', 'rb') as file:
                content = file.read()
                assert b'\nbC0 ??????????????\n' in content

            # Delete comment

            try:
                self.check('.bubble_content > DIV > SPAN').click()
            except: # pylint: disable=bare-except
                pass
            time.sleep(0.5)
            with open('COMPILE_REMOTE/test/LOGS/xxx/journal.log', 'rb') as file:
                content = file.read()
                assert b'\nb-0\n' in content
                assert b'\nbC0 ???????????????\n' in content


    def click(self, path):
        """Click on an element, retry if not yet possible"""
        for _ in range(3):
            try:
                element = self.check(path)
                element.click()
                return element
            except (selenium.common.exceptions.ElementNotInteractableException,
                    selenium.common.exceptions.StaleElementReferenceException):
                time.sleep(0.5)
        raise ValueError(f'Element {path} no clickable')

    def test_dates(self, start, end, check, state):
        """No feedback exam even if allowed"""
        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#start')
            self.control('a')
            self.check('#start').send_keys(start)
            self.click('#stop')
            self.check('#server_feedback', {'innerHTML': Contains('Start date updated')})
            self.click('#stop')
            self.control('a')
            self.check('#stop').send_keys(end)
            self.click('#start')
            self.check('#server_feedback', {'innerHTML': Contains('Stop date updated')})
            self.check(f'#state OPTION[value="{state}"]').click()
        self.goto('=REMOTE=test')
        self.check('BODY', check)

    def test_feedback(self):
        """Test feedback"""
        student = f'anonyme_{self.ticket}'
        no_grades = Contains('GRADES = null')
        no_grade = Contains('GRADE = null')
        no_details = Contains('NOTATION = ""')
        no_feedback = {'innerHTML': no_grades and no_grade and no_details}
        nothing = { 'innerHTML': ~Contains('ccccc.js') }
        self.test_dates('2099-01-01 01:00:50', '2100-01-01 01:00:50', nothing, 'Grade')
        self.test_dates('2000-01-01 01:00:51', '2100-01-01 01:00:51', nothing, 'Grade')
        self.test_dates('2000-01-01 01:00:52', '2001-01-01 01:00:52', nothing, 'Grade')
        self.test_dates('2099-01-01 01:00:50', '2100-01-01 01:00:50', nothing, 'Ready')
        self.test_dates('2000-01-01 01:00:51', '2100-01-01 01:00:51', no_feedback, 'Ready')
        time.sleep(1)
        self.test_dates('2000-01-01 01:00:52', '2001-01-01 01:00:52', nothing, 'Ready')
        cases = (
            (0, 5, {'innerHTML': Not(Contains('ccccc.js'))}),
            (5, 0, {'innerHTML': Not(Contains('ccccc.js'))}),
            (5, 1, {'innerHTML': no_grades and no_grade and no_details}),
            (1, 5, {'innerHTML': no_grades and no_grade and no_details}),
            # (3, 5, {'innerHTML': no_grades and no_grade and no_details}),
            (4, 5, {'innerHTML': ~no_grades and ~no_grade and no_details}),
            (5, 5, {'innerHTML': ~no_grades and ~no_grade and ~no_details}),
            (0, 0, {'innerHTML': Not(Contains('ccccc.js'))}),
        )
        with self.admin_rights():
            while True:
                try:
                    self.goto('adm/session/REMOTE=test')
                    self.click('#state OPTION[value="Grade"]')
                    break
                except ValueError:
                    pass
            self.goto(f'grade/REMOTE=test/{student}')
            while len(self.driver.find_elements(BY_SELECTOR,
                '.grade_unselected:first-child')) == 0:
                time.sleep(0.1)
            time.sleep(0.2)
            for grade in self.driver.find_elements(BY_SELECTOR,
                '.grade_unselected:first-child'):
                grade.click()
            while len(self.driver.find_elements(BY_SELECTOR,
                '.grade_unselected:first-child')) != 0:
                time.sleep(0.1)
        for admin_feeback, grader_feedback, check in cases:
            def checkok():
                with self.admin_rights():
                    self.goto('adm/session/REMOTE=test')
                    self.click('#state OPTION[value="Grade"]')
                    self.click(f'#feedback OPTION[value="{admin_feeback}"]')
                    self.click('#start')
                    # self.check('#feedback', {'class': Equal('changed')}, nbr=100)
                    time.sleep(1)
                    self.goto(f'grade/REMOTE=test/{student}')
                    time.sleep(0.5)
                    self.click(f'#grading_feedback OPTION[value="{grader_feedback}"]')
                    self.click('.editor')
                    self.goto('adm/session/REMOTE=test')
                    self.click('#state OPTION[value="Done"]')
                    self.check('#state', {'class': Equal('changed')})
            for i in range(5): # Needed for firefox. Don't know why 'admin_rights' fails
                print('checkok', i, admin_feeback, grader_feedback, check)
                try:
                    checkok()
                    break
                except ValueError:
                    pass
            self.goto('=REMOTE=test')
            self.check('BODY', check)
        self.test_dates('2000-01-01 01:00:01', '2001-01-01 01:00:01', nothing, 'Done')

    def test_exam(self): # pylint: disable=too-many-statements
        """Test an exam"""
        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#state OPTION[value="Ready"]')
            self.click('#start')
            self.control('a')
            self.check('#start').send_keys('2000-01-01 00:00:00')
            self.click('#stop')
            self.check('#start', {'className': Equal('changed')})
            self.control('a')
            self.check('#stop').send_keys('2000-01-01 01:00:00')
            self.check('#checkpoint', {'checked': Equal(None)}).click()
            self.click('#start')
            self.check('#stop', {'className': Equal('changed')})
        self.ticket = None
        self.wait_start()
        self.check('BODY', {'innerHTML': ~Contains('/=REMOTE=test')})
        self.goto('=REMOTE=test')
        self.check('BODY', {'textContent': Contains("Donnez votre nom à l'enseignant pour qu'il vous ouvre l'examen")})

        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#start')
            self.control('a')
            self.check('#start').send_keys('2050-01-01 00:00:00')
            self.click('#stop')
            self.control('a')
            self.check('#stop').send_keys('2050-01-01 01:00:00')
            self.click('#hide_before')
        self.ticket = None
        self.wait_start()
        self.check('BODY', {'innerHTML': Not(Contains('/=REMOTE=test'))})

        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#hide_before')
            self.control('a')
            self.check('#hide_before').send_keys('1000000000')
            self.click('#start')
        self.ticket = None
        self.wait_start()
        self.check('BODY', {'innerHTML': Contains('=REMOTE=test')})

        self.goto('=REMOTE=test')
        self.check('BODY', {'textContent': Contains("Donnez votre nom à l'enseignant")})

        student = self.ticket

        self.ticket = None
        self.wait_start()
        with self.admin_rights():
            self.goto('checkpoint/REMOTE=test')
            self.check(f'DIV[login=anonyme_{student}]', {'innerHTML': Contains(student)})
            self.driver.execute_script(
                f"record('checkpoint/REMOTE=test/anonyme_{student}/Nautibus,42,42,a')")
            admin = self.ticket
            time.sleep(0.1)

            self.ticket = student
            self.goto('=REMOTE=test')
            self.check('BODY', {'textContent': Contains("pas commencé")})

            self.ticket = admin
            self.goto('adm/session/REMOTE=test')
            self.click('#start')
            self.control('a')
            self.check('#start').send_keys('2000-01-01 00:00:00')
            self.click('#stop')
            self.control('a')
            duration = 5
            stop = time.localtime(time.time() + duration)
            self.check('#stop').send_keys(time.strftime('%Y-%m-%d %H:%M:%S', stop))
            self.click('#start')
            time.sleep(0.2)

            self.ticket = student
            self.goto('=REMOTE=test')
            time.sleep(0.2)
            self.check('.editor').send_keys(' /**/')
            time.sleep(0.2)
            self.check('.save_button', {'state': Equal('ok')}).click()
            self.check('#popup_input').send_keys(Keys.ENTER)
            self.check('.save_button', {'state': Equal('ok')})
            self.move_cursor('.editor')
            self.check('.editor').send_keys(' /*2*/')
            time.sleep(duration)
            self.check_alert("C'est fini", accept=True, required=True, nbr=10)
            self.check_alert("C'est fini", accept=True, required=False, nbr=5)
            self.ticket = admin
            self.goto('adm/session/REMOTE=test')
            time.sleep(0.1)
            self.check_alert(accept=True, required=False, nbr=10)
            self.check('#checkpoint', {'checked': Equal('true')}).click()
            self.click('#stop')
            self.control('a')
            self.check('#stop').send_keys('2100-01-01 01:00:00')
            self.click('#start')
            time.sleep(0.1)

    def create_session_xxx(self):
        """Create a fake session"""
        if not os.path.exists('COMPILE_REMOTE/xxx'):
            os.mkdir('COMPILE_REMOTE/xxx')
        with open('COMPILE_REMOTE/xxx/questions.py', 'w', encoding='utf-8') as file:
            file.write('''
COURSE_OPTIONS = {'state': 'Ready', 'checkpoint': False}
class Q1(Question):
    def question(self):
        return "TheQuestion"
    def tester(self):
        self.display('TheEnd')
    def default_answer(self):
        return "TheAnswer"
#

''')
        os.system('make COMPILE_REMOTE/xxx/questions.js')

    def delete_session_xxx(self):
        """Delete fake session"""
        for name in ('xxx', 'xxxx'):
            if os.path.exists('COMPILE_REMOTE/' + name):
                with self.admin_rights():
                    self.goto(f'adm/reset/REMOTE={name}/Source')
                    self.check('BODY', {'innerHTML': Contains('Delete session')})

    def test_source_edit(self):
        """Test questionnary editor"""
        self.create_session_xxx()
        with self.admin_rights():
            self.goto('adm/editor/REMOTE=xxx')
            self.check('.question', {'innerHTML': Contains('TheQuestion') & Contains('>TheAnswer<')})
            self.move_cursor('.editor')
            self.check('.editor').send_keys('''class Q2(Question):
    def question(self):
        return "AnotherQuestion"
''')
            self.check('.question', {'innerHTML': Contains('AnotherQuestion')})
            self.control('s')
            self.check('#popup_input').send_keys(Keys.ENTER)
            # self.check_alert('COMPILE_REMOTE/xxx/questions.py → COMPILE_REMOTE/xxx/questions.js', accept=True, required=True)
            self.control('w')
        self.delete_session_xxx()

    def test_results(self):
        """Check session display"""
        with self.admin_rights():
            self.goto('adm/course/REMOTE=test')
            self.check('BODY', {'innerHTML': Contains('<div id="top">')})

    def test_rename(self):
        """Check session renaming"""
        self.create_session_xxx()
        self.load_page('=REMOTE=xxx')
        self.check('.editor', {'innerHTML': Contains('TheAnswer')})
        with self.admin_rights():
            self.goto('adm/session/REMOTE=xxx')
            self.click('SELECT OPTION[action="rename_session"]')
            self.check_alert(keys="xxxx")
            self.check('BODY', {'innerHTML': Contains('«REMOTE=xxx» Renamed as «REMOTE=xxxx»')})
        self.delete_session_xxx()

    def load_zip_real(self, url):
        """Wait the ZIP file downloading"""
        # Using self.goto() will lock selenium firefox driver
        for i in range(3): # Sometime ZIP loading fails
            print('\t\tLoad zip, try: ', i)
            self.driver.execute_script(
                f"window.open('{URL}{url}/test.zip?ticket={self.ticket}')")
            print('\t\tWindow opened')
            for _ in range(20):
                time.sleep(0.1)
                names = glob.glob(os.path.expanduser('~/*/test.zip'))
                if names:
                    print(f'\t\tFound {len(names)} in ~/*/test.zip')
                    return names
                names = glob.glob(os.path.expanduser('~/test.zip'))
                if names:
                    print(f'\t\tFound {len(names)} in ~/test.zip')
                    return names
        raise ValueError('Downloaded file not found')
    def load_zip(self, url):
        """Retrieve a ZIP and returns the filename list"""
        names = self.load_zip_real(url)
        print('\t\t', names)
        self.goto('x')
        name = names[0]
        while os.path.getsize(name) == 0:
            time.sleep(0.1)
        p = subprocess.run(['unzip', '-l', name], capture_output=True, check=True)
        # subprocess.run(['cp', name, '/tmp/toto.zip'], check=True)
        os.unlink(name)
        for i in p.stdout.split(b'\n'):
            print(f'\t\t{i}')
        return p.stdout

    def test_zip(self):
        """Load session ZIP"""
        with self.admin_rights():
            files = self.load_zip('adm/get/COMPILE_REMOTE')
            for value in (b'questions.py', b'questions.js', b'questions.json', b'session.cf'):
                assert b'COMPILE_REMOTE/test/' + value in files

    def test_media(self):
        """Media: Uploading Listing Removing"""
        save_ticket = self.ticket
        response = requests.get(URL, verify=False, timeout=60)
        self.ticket = response.text.split('TICKET = "')[1].split('"')[0]
        with self.admin_rights():
            with open('COMPILE_REMOTE/grapic/MEDIA/chien.png', 'rb') as file:
                content = file.read()
            response = requests.post(
                f"{URL}upload_media/REMOTE/grapic?ticket={self.ticket}",
                data={'filename': 'xxx-test.png'},
                files={'course': ('xxx-test.png', content, 'text/plain')},
                verify=False, timeout=60
            )
            assert 'src="media/REMOTE=grapic/xxx-test.png' in response.text
        self.ticket = save_ticket
        with self.admin_rights():
            self.goto('adm/session/REMOTE=grapic')
            self.click('#Media')
            self.driver.switch_to.frame(1)
            retry(lambda: len(self.driver.find_elements(BY_SELECTOR, 'BUTTON')) != 3)
            for i in self.driver.find_elements(BY_SELECTOR, 'BUTTON'):
                if 'grapic/delete/xxx-test.png' in i.get_attribute('outerHTML'):
                    i.click()
            retry(lambda: len(self.driver.find_elements(BY_SELECTOR, 'BUTTON')) != 2)
            self.driver.switch_to.default_content()

    def test_git(self):
        """GIT"""
        def upload(src, name="_new_"):
            return requests.post(
                f"{URL}upload_course/REMOTE/{name}?ticket={self.ticket}",
                data={'filename': 'xxx.py'},
                files={'course': ('xxx.py', src, 'text/plain')},
                verify=False, timeout=60)
        def get_state():
            files = [
                "COMPILE_REMOTE/xxx/" + i
                for i in "questions.py questions.json session.cf questions.js".split(' ')
            ]
            with subprocess.Popen(['cat', *files],
                                  stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as process:
                return process.stdout.read()

        response = requests.get(URL, verify=False, timeout=60)
        self.delete_session_xxx()
        save_ticket = self.ticket
        self.ticket = response.text.split('TICKET = "')[1].split('"')[0]
        with self.admin_rights():
            self.goto('checkpoint/*')

            print("\tUpload bad source")
            response = upload("class Q1(Question):\n pass\n")
            assert 'background:#FAA;">ERROR' in response.text
            assert not os.path.exists('COMPILE_REMOTE/xxx')

            print("\tUpload good source")
            response = upload("class Q1(Question):\n    pass\n")
            assert '<td class="clipped course"><div>xxx' in response.text
            good_content = get_state()

            print("\tUpload good source but no replace")
            response = upload("class Q2(Question):\n    pass\n")
            assert 'background:#FAA;">«COMPILE_REMOTE/xxx» file exists!' in response.text
            assert get_state() == good_content

            print("\tReplace a non existing session")
            response = upload("class Q1(Question):\n    pass\n", "xxxxx")
            assert '500 Internal Server Error' in response.text

            print("\tReplace good source by a bad one")
            response = upload("cl ass Q1(Question):\n    pass\n", "xxx")
            assert 'background:#FAA">ERROR: Unexpected token' in response.text
            if get_state() != good_content:
                for a, b in zip(get_state().split(b'\n'), good_content.split(b'\n')):
                    print(a)
                    if a != b:
                        print(b)
                        break
                raise ValueError('bug')
        self.ticket = save_ticket

        print("\tCreate a local repository")
        os.system("""
        (
        rm -rf XXX
        cp -a COMPILE_REMOTE/xxx XXX
        cd XXX
        git init
        git add questions.py
        git commit -a -m "First commit"
        ) >/dev/null
        """)

        with self.admin_rights():
            print("\tC5 pull with identical directories")
            self.goto('adm/session/REMOTE=xxx')
            self.click('#git_url')
            self.control('a')
            self.check('#git_url').send_keys(f"file://{os.getcwd()}/XXX")
            self.click('#start')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains('nothing to commit, working tree clean')
                    & Contains("questions.js' is up to date.")
                }
            )

            print("\tC5 pull good changes")
            os.system("""
                    (
                    cd XXX
                    echo '# Change 1' >>questions.py
                    git commit -a -m "Change 1"
                    ) >/dev/null
                    """)
            self.goto('adm/session/REMOTE=xxx')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains("No local changes to save")
                    & Contains("questions.py | 1 +")
                    & Contains("No stash entries")
                    & Contains("questions.js OK")
                    & Contains("questions.json OK")
                }
            )

            print("\tC5 pull no change on C5 change")
            with open('COMPILE_REMOTE/xxx/questions.py', 'a', encoding='utf-8') as file:
                file.write("# Change C5\n")
            self.goto('adm/session/REMOTE=xxx')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains("Saved working directory and index state WIP on master")
                    & Contains("Already up to date")
                    & Contains("# START #")
                    & Contains("+# Change C5")
                    & Contains("# STOP #")
                    & Contains("questions.js OK")
                    & Contains("questions.json OK")
                }
            )

            print("\tC5 pull resynchronize")
            os.system("""
                    (
                    cd XXX
                    echo '# Change C5' >>questions.py
                    git commit -a -m "Change 2"
                    ) >/dev/null
                    """)
            self.goto('adm/session/REMOTE=xxx')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains("Saved working directory and index state WIP on master")
                    & Contains("questions.py | 1 +")
                    & Contains("nothing to commit, working tree clean")
                    & Contains("questions.js OK")
                    & Contains("questions.json OK")
                }
            )

            print("\tC5 pull changes on both sides")
            os.system("""
                    (
                    cd XXX
                    sed -i 's/Q1/Q42/' questions.py
                    git commit -a -m "Change 3"
                    ) >/dev/null
                    """)
            with open('COMPILE_REMOTE/xxx/questions.py', 'a', encoding='utf-8') as file:
                file.write("# Change C5 conflict\n")
            self.goto('adm/session/REMOTE=xxx')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains("Saved working directory and index state WIP on master")
                    & Contains("Auto-merging questions.py")
                    & Contains("no changes added to commit")
                    & Contains("# START #")
                    & Contains("+# Change C5 conflict")
                    & Contains("# STOP #")
                    & Contains("questions.js OK")
                    & Contains("questions.json OK")
                }
            )

            with open('COMPILE_REMOTE/xxx/questions.py', 'r', encoding='utf-8') as file:
                content = file.read()
            assert '# Change C5 conflict' in content
            assert 'Q42' in content

            print("\tC5 pull bad Python")
            os.system("""
                    (
                    cd XXX
                    sed -i 's/Question/BadQuestion/' questions.py
                    git commit -a -m "Change 4"
                    ) >/dev/null
                    """)
            self.goto('adm/session/REMOTE=xxx')
            self.click('OPTION[action="git_pull"]')
            self.check('BODY',
                {'innerHTML':
                    Contains("Saved working directory and index state WIP on master")
                    & Contains("Auto-merging questions.py")
                    & Contains("questions.py | 2 +-\n")
                    & Contains("1 file changed, 1 insertion(+), 1 deletion(-)")
                    & Contains("# START #")
                    & Contains("\n+# Change C5 conflict")
                    & Contains("# STOP #")
                    & Contains("questions.js OK")
                    & Contains("questions.json FAIL")
                }
            )

            with open('COMPILE_REMOTE/xxx/questions.js', 'r', encoding='utf-8') as file:
                content = file.read()
            assert 'Q42' in content
            assert 'a_not_existing_variable' not in content

        self.delete_session_xxx()

    def test_completion(self):
        """Test completion"""
        self.load_page('=JS=introduction')
        self.goto_initial_version()
        base = 'aa aaa aab ab abb bbb dd\n'
        def check(expected):
            retry(lambda: self.driver.execute_script("return ccccc.source")
                          if self.driver.execute_script("return ccccc.source").strip() != expected
                          else False)
        def options(expected):
            completion = self.check('.completion')
            if 'display: none' in completion.get_attribute('style'):
                opt = ''
            else:
                opt = completion.get_attribute('innerHTML')
                opt = opt.replace('</option>', '')
                opt = opt.replace('<option class="">', ',')
                opt = opt.replace('<option>', ',')
                opt = opt.replace('<option class="active_completion">', ',*')
                opt = opt[1:]
            if opt == expected:
                return False
            return opt

        for text, menu, expected in (
                ('b', ''                 , 'bbb'),
                ('d', ''                 , 'dd' ),
                ('a', 'aa,aaa,aab,ab,abb', 'a'  ),
                ):
            editor = self.move_cursor('.editor')
            editor.click()
            self.control('a')
            self.control('x')
            editor.send_keys(base.strip())
            editor.send_keys(Keys.ENTER) # To please Firefox
            editor.send_keys(text)
            check(base + text)

            self.control(' ')
            check(base + expected)
            retry(lambda: options('*' + menu)) # pylint: disable=cell-var-from-loop

            if not menu:
                retry(lambda: options(''))
                continue

            # Cursor move in menu
            menu2 = menu.replace(',', ',*', 1)
            editor.send_keys(Keys.ARROW_DOWN) # Second line
            retry(lambda: options(menu2)) # pylint: disable=cell-var-from-loop
            editor.send_keys(Keys.ARROW_UP) # First line
            retry(lambda: options('*' + menu)) # pylint: disable=cell-var-from-loop

            # Other keys hide the menu
            editor.send_keys('a')
            retry(lambda: options(''))
            check(base + text + 'a')

            # Use Enter in the menu
            editor.send_keys(Keys.BACKSPACE)
            check(base + expected)
            self.control(' ')
            retry(lambda: options('*' + menu)) # pylint: disable=cell-var-from-loop
            editor.send_keys(Keys.ENTER)
            first_item = menu.split(',', 1)[0]
            check(base + first_item) # First item

            # Use click in the menu
            # Impossible to make work, clicking on datalist option is forbidden
            # for _ in range(len(first_item)-1):
            #     editor.send_keys(Keys.BACKSPACE)
            # check(base + expected)
            # self.control(' ')
            # retry(lambda: options('*' + menu))
            # second_item = menu.split(',')[1]
            # # Selenium bug: selector «.completion OPTION:nth-child(2)» is rejected
            # # self.move_cursor('.completion OPTION:nth-child(2)', 3, 3)
            # for i in self.driver.find_elements(BY_SELECTOR, 'OPTION:nth-child(2)'):
            #     if i.get_attribute('innerHTML') == second_item:
            #         action = selenium.webdriver.ActionChains(self.driver)
            #         action.move_to_element(i)
            #         action.click_and_hold()
            #         action.release()
            #         action.perform()
            #         break
            # # sys.stdin.readline()
            # retry(lambda: options(''))
            # check(base + second_item)

    def test_manage_tree(self):
        """Test tree ticking and export"""
        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            self.click('#Manage')
            self.check('#tree')
            labels = self.driver.find_elements(BY_SELECTOR, '#tree LABEL')
            inputs = self.driver.find_elements(BY_SELECTOR, '#tree INPUT')
            export_button, _import_button, _reset_button = self.driver.find_elements(BY_SELECTOR, '#tree_menu BUTTON')
            retry(lambda: not export_button.get_attribute('disabled'))
            state = self.driver.execute_script("return get_state()")
            assert state == ''
            labels[0].click() # Check all
            retry(lambda: export_button.get_attribute('disabled'))
            retry(lambda: not inputs[-1].get_attribute('checked'))
            state = set(self.driver.execute_script("return get_state()").split(' '))

            # Unclick last
            labels[-1].click()
            retry(lambda: inputs[-1].get_attribute('checked'))
            state2 = set(self.driver.execute_script("return get_state()").split(' '))
            assert state - state2 == set(('messages',))
            retry(lambda: export_button.get_attribute('disabled'))

            # Uncheck all
            labels[0].click() # Uncheck all
            retry(lambda: inputs[-1].get_attribute('checked')) # Always unchecked
            state2 = self.driver.execute_script("return get_state()")
            assert state2 == ''
            retry(lambda: not export_button.get_attribute('disabled'))

            # Export
            time.sleep(0.1)
            files = self.load_zip('adm/export/REMOTE=test/' + ' '.join(state))
            for name in (b'session.cf', b'questions.py'):
                assert b'C5/COMPILE_REMOTE/test/' + name in files
            assert files.count(b' C5/') - files.count(b'/anonyme_') == 3

            if not os.path.exists('COMPILE_REMOTE/test/MEDIA'):
                os.mkdir('COMPILE_REMOTE/test/MEDIA')
            open('COMPILE_REMOTE/test/MEDIA/foo.png', 'wb').close()
            if not os.path.exists('COMPILE_REMOTE/test/LOGS'):
                os.mkdir('COMPILE_REMOTE/test/LOGS')
            if not os.path.exists('COMPILE_REMOTE/test/LOGS/john.doe'):
                os.mkdir('COMPILE_REMOTE/test/LOGS/john.doe')
            open('COMPILE_REMOTE/test/LOGS/john.doe/journal.log', 'wb').close()
            open('COMPILE_REMOTE/test/LOGS/john.doe/grades.log', 'wb').close()
            files = self.load_zip('adm/export/REMOTE=test/' + ' '.join(state))
            for name in (b'session.cf', b'questions.py', b'MEDIA/foo.png',
                         b'LOGS/john.doe/journal.log', b'LOGS/john.doe/grades.log'):
                assert b'C5/COMPILE_REMOTE/test/' + name in files
            assert files.count(b' C5/') - files.count(b'/anonyme_') == 6

            # Filtered export (do not check individual session attributes)
            state.discard('Grades')
            state.discard('Journal')
            state.discard('Media')
            files = self.load_zip('adm/export/REMOTE=test/' + ' '.join(state))
            for name in (b'session.cf', b'questions.py'):
                assert b'C5/COMPILE_REMOTE/test/' + name in files
            assert files.count(b' C5/') - files.count(b'/anonyme_') == 3

    def test_manage_import(self):
        """Test filtered import"""
        with open('tests_import.zip', 'rb') as file:
            zip_content = file.read()
        def send(what, session):
            print(f'\twhat=«{what}» session=«{session}»')
            if session:
                destination = 'one'
            else:
                destination = 'multiple'
            response = requests.post(
                f"{URL}adm/import/{what}?ticket={self.ticket}",
                data={'destination': destination, 'session': session},
                files={'zip': ('foo.zip', zip_content, 'application/zip')},
                verify=False, timeout=60
                )
            return response.text

        save_ticket = self.ticket
        response = requests.get(URL, verify=False, timeout=60)
        self.ticket = response.text.split('TICKET = "')[1].split('"')[0]
        with self.admin_rights():
            self.goto('adm/session/REMOTE=test')
            output = send('sequential', '')
            if output != '<br><span style="color:#BBB">C5/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/</span><h1>COMPILE_REMOTE/test</h1>\n<br><span style="color:#BBB">C5/COMPILE_REMOTE/test/</span><br>C5/COMPILE_REMOTE/test/session.cf Merge 2 lines into the current file. 108 not appended. <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/journal.log</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/grades.log</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/foo.png</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/questions.py</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/answer.c</span><h1>Compile and Load configs</h1><h2>COMPILE_REMOTE/test</h2><pre>make: &#x27;COMPILE_REMOTE/test/questions.js&#x27; is up to date.\n</pre>':
                raise ValueError(repr(output))
            output = send('Source', '')
            if output != '<br><span style="color:#BBB">C5/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/</span><h1>COMPILE_REMOTE/test</h1>\n<br><span style="color:#BBB">C5/COMPILE_REMOTE/test/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/session.cf</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/journal.log</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/grades.log</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/foo.png</span><br>C5/COMPILE_REMOTE/test/questions.py Unchanged content. <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/</span><br>C5/COMPILE_REMOTE/test/SRC/answer.c Unchanged content. <h1>Compile and Load configs</h1><h2>COMPILE_REMOTE/test</h2><pre>make: &#x27;COMPILE_REMOTE/test/questions.js&#x27; is up to date.\n</pre>':
                raise ValueError(repr(output))
            output = send('Journal Grades Media', '')
            if output != '<br><span style="color:#BBB">C5/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/</span><h1>COMPILE_REMOTE/test</h1>\n<br><span style="color:#BBB">C5/COMPILE_REMOTE/test/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/session.cf</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/</span><br>C5/COMPILE_REMOTE/test/LOGS/john.doe/journal.log Unchanged content. <br>C5/COMPILE_REMOTE/test/LOGS/john.doe/grades.log Unchanged content. <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/</span><br>C5/COMPILE_REMOTE/test/MEDIA/foo.png Unchanged content. <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/questions.py</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/answer.c</span><h1>Compile and Load configs</h1><h2>COMPILE_REMOTE/test</h2><pre>make: &#x27;COMPILE_REMOTE/test/questions.js&#x27; is up to date.\n</pre>':
                raise ValueError(repr(output))

            # Import into another session
            output = send('start Source Journal Grades Media', 'TOTO=XXX')
            assert "Bad compiler" in output

            output = send('sequential Source Journal Grades Media', 'REMOTE=XXX')
            if output != '<br><span style="color:#BBB">C5/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/</span><br>C5/COMPILE_REMOTE/test/session.cf <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/</span><br><span style="color:#BBB">C5/COMPILE_REMOTE/test/LOGS/john.doe/</span><br>C5/COMPILE_REMOTE/test/LOGS/john.doe/journal.log <br>C5/COMPILE_REMOTE/test/LOGS/john.doe/grades.log <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/MEDIA/</span><br>C5/COMPILE_REMOTE/test/MEDIA/foo.png <br>C5/COMPILE_REMOTE/test/questions.py <br><span style="color:#BBB">C5/COMPILE_REMOTE/test/SRC/</span><br>C5/COMPILE_REMOTE/test/SRC/answer.c <h1>Compile and Load configs</h1><h2>COMPILE_REMOTE/XXX</h2><pre>COMPILE_REMOTE/XXX/questions.py â\x86\x92 COMPILE_REMOTE/XXX/questions.json OK\nCOMPILE_REMOTE/XXX/questions.py â\x86\x92 COMPILE_REMOTE/XXX/questions.js OK\nQEnd: answer.c\n</pre>':
                raise ValueError(repr(output))

            assert os.path.exists('COMPILE_REMOTE/XXX/questions.py')
            assert os.path.exists('COMPILE_REMOTE/XXX/session.cf')
            assert os.path.exists('COMPILE_REMOTE/XXX/MEDIA/foo.png')
            assert os.path.exists('COMPILE_REMOTE/XXX/LOGS/john.doe/grades.log')
            assert os.path.exists('COMPILE_REMOTE/XXX/LOGS/john.doe/journal.log')
            assert os.path.exists('COMPILE_REMOTE/XXX/SRC/answer.c')
            with open('COMPILE_REMOTE/XXX/session.cf', 'rb') as file:
                content = file.read()
            assert content.count(b'\n') in (2, 3)
            assert b"\n('sequential', 1)\n" in content
            # assert b"\n('keys_stats', " in content  # Missing most the time
        self.ticket = save_ticket

    def test_manage_reset(self):
        """Test filtered reset"""
        self.delete_session_xxx()
        os.system('''
        unzip tests_import.zip
        mv C5/COMPILE_REMOTE/test COMPILE_REMOTE/xxx
        rm -r C5
        make COMPILE_REMOTE/xxx/questions.js
        ''')
        # inflating: C5/COMPILE_REMOTE/test/questions.py
        with self.admin_rights():
            for filename, what, message in (
                    ('MEDIA'                    , 'Media'          , 'Delete all media'),
                    ('LOGS/john.doe/journal.log', 'Journal'        , 'Delete COMPILE_REMOTE/xxx/LOGS/john.doe/journal.log'),
                    ('LOGS/john.doe/grades.log' , 'Grades'         , 'Delete COMPILE_REMOTE/xxx/LOGS/john.doe/grades.log'),
                    ('LOGS'                     , 'Journal Grades' , 'Delete students works, comments and grades'),
                    ):
                print(f'\tReset {what} {filename}')
                filename = f'COMPILE_REMOTE/xxx/{filename}'
                assert os.path.exists(filename)
                self.goto(f'adm/reset/REMOTE=xxx/{what}')
                assert not os.path.exists(filename)
                self.check('BODY', {'innerHTML': Contains(message) & ~Contains('BUG')})

            self.goto('adm/reset/REMOTE=xxx/start')
            self.check('BODY', {
                'innerHTML': Contains("Reset config attributes ['start']") & ~Contains('BUG')})
            with open('COMPILE_REMOTE/xxx/session.cf', 'rb') as file:
                content = file.read()
            assert b"('start', '2000-01-01 00:00:00'" in content
            assert b"('active_teacher_room', 'anonyme_17751431971'," in content

            self.goto('checkpoint/REMOTE=xxx')
            self.check('BODY', {'innerHTML': Contains('id="timetravel')})

            retry(lambda:
                sorted(self.driver.execute_script("return STUDENT_DICT"))[:-1] != ['anonyme_17751431971', 'anonyme_17751432384', 'anonyme_17751432396', 'anonyme_17751432437', 'anonyme_177514324510', 'anonyme_17751432459'],
                fail_hook=lambda: sorted(self.driver.execute_script("return STUDENT_DICT"))[:-1])

            self.goto('adm/reset/REMOTE=xxx/active_teacher_room state start')
            self.check('BODY', {
                'innerHTML': Contains("Reset config attributes ['active_teacher_room', 'state']") & ~Contains('BUG')})
            with open('COMPILE_REMOTE/xxx/session.cf', 'rb') as file:
                content = file.read()
            assert b"'active_teacher_room'" not in content

            self.goto('=REMOTE=xxx')
            self.check('BODY', {'innerHTML': Contains('COURSE_CONFIG') & ~Contains('BUG')})
            config = self.driver.execute_script("return COURSE_CONFIG")
            assert config['start'] == '2000-01-01 00:00:00'

            time.sleep(1)
            self.goto('checkpoint/REMOTE=xxx')
            try:
                self.check('BODY', {'innerHTML': Contains('id="timetravel')})
            except ValueError:
                print('*'*999)
                sys.stdin.readline()
            retry(lambda: 'anonyme_17751431971' in self.driver.execute_script("return STUDENT_DICT"))

    def test_bloc(self):
        """Test menu on bloc titles"""
        for i in ('COMPILE_REMOTE/XXXX', 'COMPILE_REMOTE/XXXX/LOGS', 'COMPILE_REMOTE/XXXX/LOGS/john.doe'):
            if not os.path.exists(i):
                os.mkdir(i)
        with open('COMPILE_REMOTE/XXXX/questions.py', 'w', encoding='ascii') as file:
            file.write('''
class Q(Question):
    def question(self):
        return 'XXXX-Q'
    def expected_answer(self):
        return 'XXXX-expected'
    def grading_ladder(self):
        return 'XXXX-grading'
    def test(self):
        pass''')
        with open('COMPILE_REMOTE/XXXX/session.cf', 'w', encoding='ascii') as file:
            file.write('''
('state', 'Done')
('feedback', 5)
''')
        with open('COMPILE_REMOTE/XXXX/LOGS/john.doe/journal.log', 'w', encoding='ascii') as file:
            file.write('''T1775229020
Ojohn.doe 192.168.0.1 3
Q0
T1775229051
IXXX-answer
''')
        os.system('make COMPILE_REMOTE/XXXX/questions.js')
        with self.admin_rights():
            self.goto('grade/REMOTE=XXXX/john.doe')
            self.check('#popup_ok').click()
            retry(lambda: len(self.driver.find_elements(BY_SELECTOR, '.select-correction')) != 6)
            self.check('.floating_bloc', {'innerHTML': ~Contains('XXXX-expected') & ~Contains('XXXX-Q')})
            self.check('.save_history', {'style': Contains('rgb(255, 0, 0)')})
            time.sleep(0.1)
            self.check('.executor .select-correction').click()
            self.check('.executor .select-correction OPTION:nth-child(2)').click()
            self.check('.floating_bloc', {'innerHTML': Contains('XXXX-expected')})
            self.check('.executor .select-correction OPTION:nth-child(3)').click()
            self.check('.floating_bloc', {'innerHTML': Contains('XXXX-Q')})

    def test_auto_grading(self):
        """Test automatic grading for COMPILE_REMOTE PYODIDE"""
        self.test_auto_grading_real(compiler='REMOTE', append='cout << "Au revoir";')
        self.test_auto_grading_real(compiler='PYODIDE', append='print("Au revoir")')

    def test_auto_grading_real(self, compiler, append):
        """Test automatic grading"""
        # The first student answers the two questions
        student1 = self.ticket
        self.load_page(f'={compiler}=tests_correction')
        editor = self.check('.editor')
        self.control(Keys.END, quiet=True)
        editor.send_keys(Keys.ARROW_LEFT)
        editor.send_keys('\n' + append + '\n')
        self.check('.executor INPUT', nbr=1000).click() # Loading pyodide takes time
        time.sleep(0.2)
        editor.click()
        editor.send_keys(Keys.F9)
        time.sleep(0.2)
        self.check('.executor INPUT').send_keys('4')
        self.check('.executor INPUT').send_keys(Keys.ENTER)
        while True:
            inputs = self.driver.find_elements(BY_SELECTOR, '.executor INPUT')
            if len(inputs) == 2:
                break
            time.sleep(0.1)
        inputs[-1].send_keys('5')
        inputs[-1].send_keys(Keys.ENTER)
        self.check_dialog('⭐')
        self.check('.question', {'innerHTML': Contains('42')})
        self.check_dialog('⭐')
        self.driver.back()

        # The second student answers partly the first question
        self.ticket = None
        self.goto('')
        self.ticket = self.driver.current_url.split('?ticket=')[1]
        student2 = self.ticket
        self.load_page(f'={compiler}=tests_correction')
        self.check('.executor INPUT', nbr=1000).send_keys('4') # Loading pyodide takes time

        with self.admin_rights():
            # Manual grading rejected because in Ready state
            self.goto(f'grade/{compiler}=tests_correction/anonyme_{student1}')
            self.check('BUTTON[g="12"][v="-1"]').click()
            self.check_dialog('Notation non autorisé')

            # Automatic grading impossible because in Ready state
            self.goto(f'grading/{compiler}=tests_correction/anonyme_{student1}/anonyme_{student2}')
            self.check('TABLE', {'innerHTML': Contains('<td>2<')})
            self.check("#auto_grading", {'disabled': Equal('true')})

            # Allow grading
            self.goto(f'adm/session/{compiler}=tests_correction')
            self.click('#state OPTION[value="Grade"]')
            self.click('#Access')
            self.move_cursor('#graders')
            self.control('a')
            self.check('#graders').send_keys(f'\nanonyme_{self.ticket}')
            self.check('#proctors').click()

            # Manual grading
            self.goto(f'grade/{compiler}=tests_correction/anonyme_{student1}')
            self.check('BUTTON[g="12"][v="-1"]').click()
            self.check('BUTTON[g="12"][v="-1"]', {'className': Equal('grade_selected')})
            # Give the grade to another teacher
            with open(f'COMPILE_{compiler}/tests_correction/LOGS/anonyme_{student1}/grades.log', 'r', encoding='utf-8') as file:
                content = file.read()
            with open(f'COMPILE_{compiler}/tests_correction/LOGS/anonyme_{student1}/grades.log', 'w', encoding='utf-8') as file:
                file.write(content.replace('*anonyme_', 'ANOTHER'))

            # Automatic grading status (do not grade)
            self.goto(f'grading/{compiler}=tests_correction/anonyme_{student1}/anonyme_{student2}')
            self.check('TABLE', {'innerHTML': Contains('<td>2<') & Contains('<td>-1.00</td><td>1<')})

            # Automatic grading for one student
            self.goto(f'grade/{compiler}=tests_correction/anonyme_{student1}#auto_grading')
            self.check('#grading_value', {'textContent': Equal('8.00')}, nbr=1000)

            # Automatic grading multiple students
            self.goto(f'grading/{compiler}=tests_correction/anonyme_{student1}/anonyme_{student2}')
            self.check('TABLE', {'innerHTML': Contains('<td>2<') & Contains('<td>8.00</td><td>6<')})

            self.check("#auto_grading").click()
            self.check('TABLE', {'innerHTML': Contains('<td>7.00</td><td><e>5<') & Contains('<td>8.00</td><td>6<') }, nbr=1000)

    def test_bad_scroll(self):
        """Search a case with a bad scroll VERY LONG TEST : 10 minutes"""
        self.load_page('=JS=introduction')
        self.goto_initial_version()
        self.select_all()
        editor = self.check('.editor')
        editor.send_keys(Keys.F9)
        editor.send_keys('\n'.join(str(i) for i in range(300)))
        self.check('.layered', {'scrollTop': GreaterInt(1000)})

        def action_1():
            self.move_cursor('.editor', 10, 300)
            editor.click()
        def action_2():
            editor.send_keys(Keys.ARROW_LEFT)
        def action_3():
            editor.send_keys(Keys.ARROW_RIGHT)
        def action_4():
            editor.send_keys(Keys.HOME)
        def action_5():
            editor.send_keys(Keys.END)
        def action_6():
            editor.send_keys(Keys.TAB)
        def action_7():
            editor.send_keys('X')
        def action_8():
            editor.send_keys(Keys.F8)

        actions = [
            action_1,
            action_2,
            action_3,
            action_4,
            action_5,
            action_6,
            action_7,
            action_8
            ]

        for i in actions:
            for j in actions:
                for k in actions:
                    print('       ', i.__name__, j.__name__, k.__name__)
                    self.control(Keys.END, quiet=True)
                    # time.sleep(0.2)
                    editor.send_keys('Z')
                    # time.sleep(0.2)
                    i()
                    # time.sleep(0.2)
                    j()
                    # time.sleep(0.2)
                    k()
                    # time.sleep(0.2)
                    # if i == action_1 and j == action_6 and k == action_3:
                    #     print("Press Enter when you are donne with inpecting")
                    #     sys.stdin.readline()
                    editor.send_keys(Keys.ENTER)
                    self.check('.layered', {'scrollTop': GreaterInt(1000)}, nbr=1, quiet=True)

    def test_random(self):
        """Tests inputs"""
        self.load_page('=REMOTE=tests_random')
        time.sleep(0.2)

        def next_round():
            time.sleep(0.2)
            try:
                self.check('.question BUTTON').click()
            except: # pylint: disable=bare-except
                self.check('.question BUTTON').click()
        def check_index(value):
            index = self.check('.questions:nth-child(2)').get_attribute('innerHTML')
            index = index.replace(' style=""', '')
            if index != '<div class="tips"><div>Get a single random</div><div>Check that random_version() does not returns twice the same</div></div><style></style>' + value:
                raise ValueError(
                    "\nExpected: " + value + "\n" + "\nComputed: " + index)
        def try_answer(title):
            try:
                answer = self.check('#test_answer').get_attribute('textContent')
            except: # pylint: disable=bare-except
                time.sleep(0.2)
                answer = self.check('#test_answer').get_attribute('textContent')
            editor = self.move_cursor('.editor')
            source = editor.get_attribute('innerHTML')
            self.driver.execute_script("arguments[0].innerHTML = arguments[1]",
                editor, source.replace('NUMBER', answer))
            self.f9()
            self.check('.executor', {'innerText': Contains("'" + answer + "'")})
            self.check_dialog(contains='⭐', accept=True, required=True)
            if title:
                self.check('.editor_title H2', {'innerText': Contains(title)})
            try:
                self.check('.question BUTTON', nbr=2)
                raise ValueError("Unexpected next round")
            except: # pylint: disable=bare-except
                pass
            return answer

        # Answer first question
        check_index('<div class="current possible">1</div><div class="">2</div>')
        answer1 = try_answer(title="") # No start because next question
        check_index('<div class="good" onclick="ccccc.goto_question(0)">1</div><div class="current possible">2</div>')

        # Answer second question
        answer2 = try_answer(title='⭐')
        check_index('<div class="good" onclick="ccccc.goto_question(0)">1</div><div class="current good">2</div>')

        # Return to first question to take the next round
        self.check('DIV.good[onclick="ccccc.goto_question(0)"]').click()
        next_round()
        answer3 = try_answer(title='⭐⭐')
        check_index('<div class="current possible">1</div><div class="good" onclick="ccccc.goto_question(1)">2</div>')

        # Return to second question to take the second round
        self.check('DIV.good[onclick="ccccc.goto_question(1)"]').click()
        next_round()
        check_index('<div class="good" onclick="ccccc.goto_question(0)">1</div><div class="current possible">2</div>')
        answer4 = try_answer(title='⭐⭐')
        assert answer2 != answer4 # Not twice the same version in a row
        check_index('<div class="good" onclick="ccccc.goto_question(0)">1</div><div class="current good">2</div>')

        # Third round on second question
        next_round()
        answer5 = try_answer(title='⭐⭐⭐')
        assert answer2 == answer5 # Because only 2 versions

    def screenshots(self):
        """Dump screen shots"""
        self.goto('')
        self.driver.save_screenshot("xxx-home-student.png")
        self.goto('=JS=introduction')
        self.check('.executor', {'innerHTML': Contains('suis un texte')})
        self.driver.save_screenshot("xxx-try-student.png")

IN_DOCKER = not os.getenv('DISPLAY')

if os.stat('launcher').st_uid != 0:
    print("The 'launcher' must be SUID root, it is not:", file=sys.stderr)
    os.system('ls -ls launcher >&2')
    sys.exit(1)

PORT = 3
while os.path.exists(f'/tmp/.X{PORT}.lock'):
    PORT += 1

PORT = f':{PORT}'
if 'hidden' in sys.argv:
    X11 = ['Xvfb', PORT, '-noreset', '-screen', '0', '1024x768x24']
else:
    X11 = ['Xnest', PORT, '-noreset', '-geometry', '1024x768']
try:
    XNEST = subprocess.Popen( # pylint: disable=consider-using-with
        X11, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    print(X11)
    os.environ['DISPLAY'] = PORT
except FileNotFoundError:
    print(f"«{X11}» not found: run directly on your screen")
    XNEST = None

TESTS = None
EXIT_CODE = 1
try:
    while True:
        if not IN_DOCKER and 'FF' not in sys.argv and 'screenshots' not in sys.argv:
            OPTIONS = selenium.webdriver.ChromeOptions()
            OPTIONS.add_argument('ignore-certificate-errors')
            OPTIONS.add_argument('--password-store=basic')
            OPTIONS.add_argument('--use-mock-keychain')
            try:
                driver = selenium.webdriver.Chrome(options=OPTIONS)
            except selenium.common.exceptions.WebDriverException:
                service = selenium.webdriver.ChromeService(executable_path="/bin/chromedriver")
                driver = selenium.webdriver.Chrome(service=service, options=OPTIONS)
            TESTS = Tests(driver)
            TESTS.run()
            TESTS = None
        if 'CHROME' in sys.argv:
            if '1' in sys.argv or 'screenshots' in sys.argv:
                # Exit after one test
                EXIT_CODE = 0
                break
            continue # Not running Firefox
        PROFILE = selenium.webdriver.FirefoxProfile()
        PROFILE.set_preference("browser.download.dir", "/path/to/download_directory")  # Set your download directory
        PROFILE.set_preference("browser.download.folderList", 2)
        PROFILE.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/octet-stream")  # Avoid the download panel

        OPTIONS = selenium.webdriver.firefox.options.Options()
        OPTIONS.accept_untrusted_certs = True
        OPTIONS.set_preference("browser.download.panel.shown", False)
        OPTIONS.set_preference("browser.download.manager.showWhenStarting", False)
        OPTIONS.set_preference('browser.download.manager.showAlertOnComplete', False)
        OPTIONS.set_preference("browser.download.manager.closeWhenDone", True)
        OPTIONS.set_preference("browser.download.alwaysOpenPanel", False)
        OPTIONS.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/octet-stream")
        OPTIONS.set_preference("browser.helperApps.neverAsk.saveToDisk", "application/zip")
        OPTIONS.profile = PROFILE

        try:
            TESTS = Tests(selenium.webdriver.Firefox(options=OPTIONS))
        except selenium.common.exceptions.NoSuchDriverException:
            service = selenium.webdriver.firefox.service.Service(
                subprocess.run(['which', 'geckodriver'], capture_output=True, check=True
                    ).stdout.decode('utf-8').strip())
            TESTS = Tests(selenium.webdriver.Firefox(service=service, options=OPTIONS))
        TESTS.run()
        TESTS = None
        if '1' in sys.argv or 'screenshots' in sys.argv:
            # Exit after one test
            EXIT_CODE = 0
            break
        os.system('find . -name "anonyme_*" -exec rm -r {} +')
except KeyboardInterrupt:
    log('^C')
except: # pylint: disable=bare-except
    log(traceback.format_exc().strip().replace('\n', '\n\t'))
    traceback.print_exc()
    if 'nosleep' not in sys.argv:
        time.sleep(10000)
finally:
    if TESTS:
        try:
            TESTS.driver.close()
            TESTS.driver.quit()
        except: # pylint: disable=bare-except
            pass
    if XNEST:
        XNEST.terminate()
    os.system('./127 stop')
    os.system('./clean.py')
    if EXIT_CODE:
        print('********** TESTS FAILED ***********')
    sys.exit(EXIT_CODE)
