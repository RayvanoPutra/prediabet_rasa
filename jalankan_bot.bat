@off
echo === MENYALAKAN CHATBOT PREDIABEAT ===
cd C:\chatbot_GI+IC_rasa

:: Jalankan server web di background
start /b python -m http.server 8000

:: Jalankan kustom action di background
start /b rasa run actions

:: Jalankan server utama rasa di foreground (terminal utama)
rasa run --cors "*" --enable-api -p 5006
pause