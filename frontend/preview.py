# Flask API'den ayrı çalışan yerel arayüz sunucusu.
# Çalıştırmak için: python frontend/preview.py → http://127.0.0.1:5001

import os

from flask import Flask, render_template

app = Flask(__name__)
app.config["API_PORT"] = int(os.environ.get("BOOKREC_API_PORT", "5000"))


@app.get("/")
def anasayfa():
    return render_template("index.html")


@app.get("/kitap/<int:kitap_id>")
def kitap_detay(kitap_id):
    return render_template("kitap-detay.html", kitap_id=kitap_id)


@app.get("/oneriler")
def oneriler():
    return render_template("oneriler.html")


@app.get("/gecmis")
def gecmis():
    return render_template("gecmis.html")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
