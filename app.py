from flask import Flask, render_template, request

app = Flask(__name__)


@app.route("/", methods=["GET", "POST"])
def index():
    values = request.form if request.method == "POST" else {}
    return render_template("index.html", values=values)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
