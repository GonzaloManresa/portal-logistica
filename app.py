"""
Portal de Gestión Logística — Backend
--------------------------------------
Corre con: python app.py
Abre en:   http://localhost:5000

Primero importá tus datos:
  python app.py importar viajes_sucios_limpio.xlsx
"""

import sys
import sqlite3
import pandas as pd
from pathlib import Path
from flask import Flask, render_template, jsonify, request

app = Flask(__name__)
DB = "logistica.db"


# ─── BASE DE DATOS ────────────────────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS viajes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha       TEXT,
                hora_salida TEXT,
                origen      TEXT,
                destino     TEXT,
                chofer      TEXT,
                estado      TEXT,
                distancia_km REAL,
                importado_en TEXT DEFAULT (datetime('now'))
            )
        """)

def importar_excel(ruta: str):
    df = pd.read_excel(ruta)

    columnas = {
        "fecha":        "fecha",
        "hora_salida":  "hora_salida",
        "origen":       "origen",
        "destino":      "destino",
        "chofer":       "chofer",
        "estado":       "estado",
        "distancia_km": "distancia_km",
    }

    # Renombrar columnas que matcheen (flexible)
    df.columns = [c.lower().strip().replace(" ", "_") for c in df.columns]
    df = df.rename(columns={v: k for k, v in columnas.items() if v in df.columns})

    filas = 0
    with get_db() as db:
        for _, row in df.iterrows():
            db.execute("""
                INSERT INTO viajes (fecha, hora_salida, origen, destino, chofer, estado, distancia_km)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                str(row.get("fecha", "")) or None,
                str(row.get("hora_salida", "")) or None,
                str(row.get("origen", "")) or None,
                str(row.get("destino", "")) or None,
                str(row.get("chofer", "")) or None,
                str(row.get("estado", "")) or None,
                row.get("distancia_km") if pd.notna(row.get("distancia_km", None)) else None,
            ))
            filas += 1

    print(f"✅ {filas} viajes importados desde '{ruta}'")


# ─── API ──────────────────────────────────────────────────────────────────────

@app.route("/api/viajes")
def api_viajes():
    estado   = request.args.get("estado", "")
    chofer   = request.args.get("chofer", "")
    busqueda = request.args.get("q", "")

    query = "SELECT * FROM viajes WHERE 1=1"
    params = []

    if estado:
        query += " AND estado = ?"
        params.append(estado)
    if chofer:
        query += " AND chofer = ?"
        params.append(chofer)
    if busqueda:
        query += " AND (origen LIKE ? OR destino LIKE ? OR chofer LIKE ?)"
        params += [f"%{busqueda}%"] * 3

    query += " ORDER BY fecha DESC, hora_salida DESC"

    with get_db() as db:
        filas = db.execute(query, params).fetchall()

    return jsonify([dict(f) for f in filas])


@app.route("/api/kpis")
def api_kpis():
    with get_db() as db:
        total      = db.execute("SELECT COUNT(*) FROM viajes").fetchone()[0]
        entregados = db.execute("SELECT COUNT(*) FROM viajes WHERE estado='entregado'").fetchone()[0]
        en_camino  = db.execute("SELECT COUNT(*) FROM viajes WHERE estado='en_camino'").fetchone()[0]
        pendientes = db.execute("SELECT COUNT(*) FROM viajes WHERE estado='pendiente'").fetchone()[0]
        cancelados = db.execute("SELECT COUNT(*) FROM viajes WHERE estado='cancelado'").fetchone()[0]
        km_total   = db.execute("SELECT SUM(distancia_km) FROM viajes").fetchone()[0] or 0
        km_prom    = db.execute("SELECT AVG(distancia_km) FROM viajes WHERE distancia_km IS NOT NULL").fetchone()[0] or 0

        por_chofer = db.execute("""
            SELECT chofer, COUNT(*) as total,
                   SUM(CASE WHEN estado='entregado' THEN 1 ELSE 0 END) as entregados
            FROM viajes WHERE chofer IS NOT NULL
            GROUP BY chofer ORDER BY total DESC
        """).fetchall()

        por_estado = db.execute("""
            SELECT estado, COUNT(*) as total FROM viajes GROUP BY estado
        """).fetchall()

    return jsonify({
        "total": total,
        "entregados": entregados,
        "en_camino": en_camino,
        "pendientes": pendientes,
        "cancelados": cancelados,
        "km_total": round(km_total),
        "km_promedio": round(km_prom),
        "tasa_entrega": round(entregados / total * 100) if total else 0,
        "por_chofer": [dict(r) for r in por_chofer],
        "por_estado": [dict(r) for r in por_estado],
    })

@app.route("/api/filtros")
def api_filtros():
    with get_db() as db:
        estados = [r[0] for r in db.execute("SELECT DISTINCT estado FROM viajes WHERE estado IS NOT NULL ORDER BY estado").fetchall()]
        choferes = [r[0] for r in db.execute("SELECT DISTINCT chofer FROM viajes WHERE chofer IS NOT NULL ORDER BY chofer").fetchall()]
    return jsonify({"estados": estados, "choferes": choferes})


# ─── FRONTEND ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ─── ENTRY POINT ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    init_db()

    if len(sys.argv) >= 3 and sys.argv[1] == "importar":
        importar_excel(sys.argv[2])
    else:
        print("\n🚛  Portal Logística corriendo en http://localhost:5000\n")
        app.run(debug=True, port=5000)
