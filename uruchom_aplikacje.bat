@echo off
rem Uruchamia aplikacje z przyciskami (dwuklik na tym pliku).
rem Program dziala na tym komputerze, przegladarka jest tylko oknem z przyciskami.
cd /d "%~dp0"
python -m streamlit run app.py
pause
