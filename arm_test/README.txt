Arm movement test
=================

Needs only Python 3 (https://www.python.org/downloads/ - tick "Add python.exe to PATH").

1. Unzip this folder anywhere.
2. Double-click start.bat  (or run:  python run.py)

First run installs one small library (pyserial). No arm, sensor or motor is needed:
if no Arduino is found, it simulates the arm and prints every command it would send.
At the end it prints "N/N checks passed".

Options:  --sim  force simulation      --port COM3  use a specific port
