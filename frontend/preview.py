# Bu dosya sadece FRONTEND'İ ÖNİZLEMEK içindir.
# Backend ekibiniz kendi app.py'ını (gerçek route'lar, veritabanı, LLM API ile) yazacak.
# Çalıştırmak için: pip install flask  →  python preview.py  →  tarayıcıda http://127.0.0.1:5001

from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")
def anasayfa():
    return render_template("index.html")

@app.route("/kitap/<int:kitap_id>")
def kitap_detay(kitap_id):
    return render_template("kitap-detay.html")

@app.route("/oneriler")
def oneriler():
    return render_template("oneriler.html")

if __name__ == "__main__":
    app.run(debug=True, port=5001)
