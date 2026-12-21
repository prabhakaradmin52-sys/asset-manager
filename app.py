"""Asset Manager - a small IT asset management web app (Flask + SQLite)."""

import csv
import io
import os
import sqlite3
from datetime import date

from flask import (Flask, Response, abort, flash, g, jsonify, redirect,
                   render_template, request, url_for)

ASSET_TYPES = ["Laptop", "Desktop", "Monitor", "Server", "Network", "Phone", "Printer", "Software", "Other"]
STATUSES = ["Available", "Assigned", "In Repair", "Retired"]
FIELDS = ["name", "asset_type", "serial_number", "status", "assigned_to",
          "location", "purchase_date", "warranty_end", "cost", "notes"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_tag     TEXT UNIQUE,
    name          TEXT NOT NULL,
    asset_type    TEXT NOT NULL,
    serial_number TEXT UNIQUE,
    status        TEXT NOT NULL DEFAULT 'Available',
    assigned_to   TEXT,
    location      TEXT,
    purchase_date TEXT,
    warranty_end  TEXT,
    cost          REAL,
    notes         TEXT,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
        DATABASE=os.environ.get("DATABASE_PATH", os.path.join(app.instance_path, "assets.db")),
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context():
        get_db().executescript(SCHEMA)

    def read_form():
        data = {f: (request.form.get(f) or "").strip() for f in FIELDS}
        errors = []
        if not data["name"]:
            errors.append("Name is required.")
        if data["asset_type"] not in ASSET_TYPES:
            errors.append("Choose a valid asset type.")
        if data["status"] not in STATUSES:
            errors.append("Choose a valid status.")
        if data["status"] == "Assigned" and not data["assigned_to"]:
            errors.append("Enter who the asset is assigned to.")
        if data["cost"]:
            try:
                data["cost"] = round(float(data["cost"]), 2)
                if data["cost"] < 0:
                    errors.append("Cost cannot be negative.")
            except ValueError:
                errors.append("Cost must be a number.")
        if data["purchase_date"] and data["warranty_end"] and data["warranty_end"] < data["purchase_date"]:
            errors.append("Warranty end cannot be before the purchase date.")
        # Store empty optional fields as NULL so UNIQUE(serial_number) allows many blanks.
        for key, value in data.items():
            if value == "":
                data[key] = None
        return data, errors

    def find_asset(asset_id):
        asset = get_db().execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if asset is None:
            abort(404)
        return asset

    def filtered_assets():
        q = (request.args.get("q") or "").strip()
        status = request.args.get("status") or ""
        asset_type = request.args.get("type") or ""
        sql, params = "SELECT * FROM assets WHERE 1=1", []
        if q:
            like = f"%{q}%"
            sql += (" AND (name LIKE ? OR asset_tag LIKE ? OR serial_number LIKE ?"
                    " OR assigned_to LIKE ? OR location LIKE ?)")
            params += [like] * 5
        if status in STATUSES:
            sql += " AND status = ?"
            params.append(status)
        if asset_type in ASSET_TYPES:
            sql += " AND asset_type = ?"
            params.append(asset_type)
        sql += " ORDER BY id DESC"
        return get_db().execute(sql, params).fetchall(), q, status, asset_type

    @app.route("/")
    def index():
        assets, q, status, asset_type = filtered_assets()
        db = get_db()
        counts = {s: 0 for s in STATUSES}
        for row in db.execute("SELECT status, COUNT(*) AS n FROM assets GROUP BY status"):
            counts[row["status"]] = row["n"]
        total_value = db.execute("SELECT COALESCE(SUM(cost), 0) FROM assets WHERE status != 'Retired'").fetchone()[0]
        today = date.today().isoformat()
        expiring = db.execute(
            "SELECT COUNT(*) FROM assets WHERE warranty_end IS NOT NULL AND status != 'Retired'"
            " AND warranty_end BETWEEN ? AND date(?, '+30 days')", (today, today)).fetchone()[0]
        return render_template("index.html", assets=assets, q=q, status=status, asset_type=asset_type,
                               counts=counts, total=sum(counts.values()), total_value=total_value,
                               expiring=expiring, today=today, statuses=STATUSES, types=ASSET_TYPES)

    @app.route("/assets/new", methods=["GET", "POST"])
    def create():
        if request.method == "POST":
            data, errors = read_form()
            if not errors:
                db = get_db()
                try:
                    cur = db.execute(
                        f"INSERT INTO assets ({', '.join(FIELDS)}) VALUES ({', '.join('?' * len(FIELDS))})",
                        [data[f] for f in FIELDS])
                    tag = f"AST-{cur.lastrowid:05d}"
                    db.execute("UPDATE assets SET asset_tag = ? WHERE id = ?", (tag, cur.lastrowid))
                    db.commit()
                    flash(f"Asset {tag} created.", "success")
                    return redirect(url_for("index"))
                except sqlite3.IntegrityError:
                    db.rollback()
                    errors.append("An asset with that serial number already exists.")
            for e in errors:
                flash(e, "error")
            return render_template("form.html", asset=data, title="Add asset",
                                   statuses=STATUSES, types=ASSET_TYPES), 400
        return render_template("form.html", asset={"status": "Available"}, title="Add asset",
                               statuses=STATUSES, types=ASSET_TYPES)

    @app.route("/assets/<int:asset_id>")
    def detail(asset_id):
        return render_template("detail.html", asset=find_asset(asset_id))

    @app.route("/assets/<int:asset_id>/edit", methods=["GET", "POST"])
    def edit(asset_id):
        asset = find_asset(asset_id)
        if request.method == "POST":
            data, errors = read_form()
            if not errors:
                db = get_db()
                try:
                    db.execute(
                        f"UPDATE assets SET {', '.join(f + ' = ?' for f in FIELDS)},"
                        " updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        [data[f] for f in FIELDS] + [asset_id])
                    db.commit()
                    flash(f"Asset {asset['asset_tag']} updated.", "success")
                    return redirect(url_for("detail", asset_id=asset_id))
                except sqlite3.IntegrityError:
                    db.rollback()
                    errors.append("An asset with that serial number already exists.")
            for e in errors:
                flash(e, "error")
            data["id"], data["asset_tag"] = asset_id, asset["asset_tag"]
            return render_template("form.html", asset=data, title=f"Edit {asset['asset_tag']}",
                                   statuses=STATUSES, types=ASSET_TYPES), 400
        return render_template("form.html", asset=asset, title=f"Edit {asset['asset_tag']}",
                               statuses=STATUSES, types=ASSET_TYPES)

    @app.route("/assets/<int:asset_id>/delete", methods=["POST"])
    def delete(asset_id):
        asset = find_asset(asset_id)
        db = get_db()
        db.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        db.commit()
        flash(f"Asset {asset['asset_tag']} deleted.", "success")
        return redirect(url_for("index"))

    @app.route("/export.csv")
    def export_csv():
        assets = filtered_assets()[0]
        buf = io.StringIO()
        writer = csv.writer(buf)
        columns = ["asset_tag"] + FIELDS + ["created_at", "updated_at"]
        writer.writerow(columns)
        for a in assets:
            writer.writerow([a[c] if a[c] is not None else "" for c in columns])
        return Response(buf.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=assets.csv"})

    @app.route("/api/assets")
    def api_assets():
        return jsonify([dict(a) for a in filtered_assets()[0]])

    @app.route("/health")
    def health():
        """Used by Docker HEALTHCHECK, load balancers and uptime monitors."""
        try:
            get_db().execute("SELECT 1").fetchone()
            return jsonify(status="ok", database="ok"), 200
        except sqlite3.Error as exc:
            return jsonify(status="error", database=str(exc)), 503

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("404.html"), 404

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)),
            debug=os.environ.get("FLASK_DEBUG") == "1")
