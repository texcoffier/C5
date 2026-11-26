# The following options are used only when the session is created.
# One created, you must edit interactivly the session parameters.
COURSE_OPTIONS = {
            'title': 'Test automatic grading',
            'compiler': 'g++',
            'state': 'Grade',
            'checkpoint': 0,
            'allow_copy_paste': 1,
            'expected_students': 'nobody',
            'positions' : {
                'question': [1, 28, 0, 30, '#EFE'],
                'tester': [1, 28, 30, 70, '#EFE'],
                'editor': [30, 40, 0, 100, '#FFF'],
                'compiler': [70, 30, 0, 30, '#EEF'],
                'executor': [70, 30, 30, 70, '#EEF'],
                'time': [80, 20, 98, 2, '#0000'],
                'index': [0, 1, 0, 100, '#0000'],
                }
            }
class Q1(Question):
    def question(self):
        return "Affiche les carrés de deux nombres saisis au clavier."
    def default_answer(self):
        return """
#include <iostream>
using namespace std;

int main() {
   int i;
   cin >> i;
   cout << i*i ;
   cin >> i;
   cout << i*i ;
}
"""
    def expectations(self):
        def TRUE(infos)            : return True
        def premier_entier()       : return '2'
        def premier_resultat(txt)  : return '4' in txt
        def deuxieme_entier()      : return '3'
        def deuxieme_resultat(txt) : return '9' in txt
        def exit_ok(infos)         : return '= 0' in infos[0] and 'Au revoir' in self.worker.execution_result

        return [
            ['EXIT', "Première exécution terminée."          , TRUE],

            ['MSG' , "Teste si le carré est bien calculé :"],
            ['IN'  , "Lecture première valeur."              , premier_entier   , [10, 1], [10, -1]],
            ['OUT' , "Affichage correcte du résultat."       , premier_resultat , [11, 2], [11,  0]],
            ['IN'  , "Lecture deuxième valeur."              , deuxieme_entier  , [12, 3], [12, -1]],
            ['OUT' , "Affichage correcte du résultat."       , deuxieme_resultat, [13, 2], [13,  0]],
            ['EXIT', "Se termine en affichant au revoir."    , exit_ok          , [14, 1], [14, -1]],
        ]

class Q2(Question):
    def question(self):
        return "Affiche 42."
    def default_answer(self):
        return """
#include <iostream>
using namespace std;

int main() {
    cout << 42 << endl;
}
"""
    def expectations(self):
        def ok(txt)        : return '42' in txt
        def exit_ok(infos) : return '= 0' in infos[0]

        return [
            ['OUT' , "Affichage correcte du résultat.", ok, [15, 3], [15, 1]],
            ['EXIT', "Se termine sans erreur."        , exit_ok],
        ]

class Q3(Question):
    def question(self):
        return "Pas d'autres questions."
