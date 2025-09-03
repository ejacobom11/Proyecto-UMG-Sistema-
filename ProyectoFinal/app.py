# ==========================
# Importaciones Flask
# ==========================
from flask import (
    Flask,
    render_template,
    request,
    session,
    redirect,
    url_for,
    Response,
    Blueprint,
    send_file,
    jsonify     
)
from functools import wraps   # Para decoradores de autenticación

# ==========================
# Conexión a la base de datos
# ==========================
from apy import obtener_conexion  # ⚠️ Tu archivo personalizado de conexión (debe existir en tu proyecto)

# ==========================
# Librerías externas
# ==========================
import pyodbc         # Conexión a SQL Server
import pandas as pd   # Manejo de DataFrames (para exportar Excel fácilmente)
import io             # Streams de memoria (para Excel/PDF en memoria)
from fpdf import FPDF # Generación de reportes PDF

import datetime


# ==========================
# Crear la app y el Blueprint
# ==========================
app = Flask(__name__)
reportes_bp = Blueprint('reportes', __name__)  # ← Define el blueprint aquí

app = Flask(__name__)
app.secret_key = 'secreto'  # Para sesiones

def redirect_con_param(ruta):
    # agrega ?ngrok-skip-browser-warning=true automáticamente
    sep = "&" if "?" in ruta else "?"
    return redirect(f"{ruta}{sep}ngrok-skip-browser-warning=true")

# ----------------------------
# DECORADOR PARA ROLES
# ----------------------------
def requiere_rol(roles_permitidos):
    def decorador(func):
        @wraps(func)
        def envoltura(*args, **kwargs):
            if 'usuario' not in session or 'rol' not in session:
                return redirect("/")
            if session['rol'] not in roles_permitidos:
                return render_template("Menu_Principal.html",
                                       usuario=session['usuario'],
                                       rol=session['rol'],
                                       mensaje_error="🚫 Acceso no autorizado para este módulo.")
            return func(*args, **kwargs)
        return envoltura
    return decorador


# ----------------------------
# VERIFICAR CREDENCIALES
# ----------------------------
def verificar_credenciales(usuario, contrasena):
    conn = obtener_conexion()
    if not conn:
        return ("❌ Error al conectar con la base de datos", False)

    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id_usuario, u.Contrasena, r.nombre_rol, e.nombre_estado
        FROM usuario u
        JOIN rol_usuario r ON u.id_rol = r.id_rol
        JOIN estado_usuario e ON u.id_estado = e.id_estado
        WHERE u.nombre = ?
    """, (usuario,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return ("❌ El usuario no existe", False)

    id_usuario_db, contrasena_db, rol_nombre, estado = row

    if estado != "Activo":
        conn.close()
        return ("❌ El usuario está inactivo. Contacte al administrador.", False)

    if contrasena != contrasena_db:
        conn.close()
        return ("❌ Contraseña incorrecta", False)

    session['usuario'] = usuario
    session['id_usuario'] = id_usuario_db
    session['rol'] = rol_nombre

    cursor.execute("INSERT INTO registro_sesiones (id_usuario) VALUES (?)", (id_usuario_db,))
    conn.commit()
    conn.close()

    return ("✅ Inicio de sesión exitoso", True)

# ----------------------------
# LOGIN
# ----------------------------
@app.route("/")
def login_form():
    return render_template("Login.html", mensaje=None)


@app.route("/login", methods=["POST"])
def login():
    usuario = request.form['usuario']
    contrasena = request.form['contrasena']
    mensaje, exito = verificar_credenciales(usuario, contrasena)
    if exito:
        return redirect("/menu")
    return render_template("Login.html", mensaje=mensaje, exito=False)


# ----------------------------
# MENÚ PRINCIPAL
# ----------------------------
@app.route("/menu")
def menu_principal():
    if 'usuario' not in session:
        return redirect("/")
    mensaje_error = request.args.get("mensaje_error")
    return render_template("Menu_Principal.html",
                           usuario=session['usuario'],
                           rol=session['rol'],
                           mensaje_error=mensaje_error)


# ----------------------------
# RUTAS Inventario-Perfileria
# ----------------------------
@app.route("/inventarios-perfileria")
@requiere_rol(["Administrador", "Asistente_perfileria", "Jefe_Perfileria"])
def inventarios_perfileria():
   return render_template("Inventarios - Perfilería_PaginaPrincipal.html")

# ----------------------------
# Mantenimiento-Admin
# ----------------------------
@app.route("/mantenimiento")
@requiere_rol(["Administrador"])
def generador_mantenimiento():
    return render_template("mantenimiento.html")



# ----------------------------
# LOGOUT
# ----------------------------
@app.route("/logout")
def logout():
    conn = obtener_conexion()
    if conn and 'id_usuario' in session:
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE registro_sesiones 
            SET fecha_fin = GETDATE() 
            WHERE id_usuario = ? AND fecha_fin IS NULL
        """, (session['id_usuario'],))
        conn.commit()
        conn.close()
    session.clear()
    return redirect("/")

# ----------------------------
# MANTENIMIENTO DE USUARIOS (solo Administrador)
# ----------------------------
@app.route("/mantenimiento-usuarios")
@requiere_rol(["Administrador"])
def mantenimiento_usuarios():
    return render_template("mantenimiento_usuarios.html")

# ----------------------------
# FORMULARIO DE REGISTRO DE USUARIO (solo Administrador)
# ----------------------------
@app.route("/registro-usuarios")
@requiere_rol(["Administrador"])
def formulario_registro_usuario():
    return render_template("registro_usuarios.html")

# ----------------------------
# GUARDAR NUEVO USUARIO
# ----------------------------
@app.route("/guardar_usuario", methods=["POST"])
@requiere_rol(["Administrador"])
def guardar_usuario():
    nombre = request.form["nombre"]
    contrasena = request.form["contrasena"]
    id_rol = request.form["id_rol"]
    id_estado = request.form["id_estado"]

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO usuario (nombre, contrasena, id_rol, id_estado)
        VALUES (?, ?, ?, ?)
    """, (nombre, contrasena, id_rol, id_estado))
    conn.commit()
    conn.close()

    return render_template("registro_usuarios.html", mensaje="Usuario registrado correctamente ✅")

# ----------------------------
# MOSTRAR USUARIOS (con contraseña) (solo Administrador)
# ----------------------------
@app.route("/mostrar-usuarios")
@requiere_rol(["Administrador"])
def mostrar_usuarios():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT 
            id_usuario, 
            nombre_usuario, 
            contrasena, 
            nombre_rol, 
            nombre_estado 
        FROM vista_usuarios_detalle
    """)
    usuarios = cursor.fetchall()
    conn.close()
    return render_template("mostrar_usuarios.html", usuarios=usuarios)

# ----------------------------
# DESACTIVAR USUARIO (solo Administrador)
# ----------------------------
@app.route("/desactivar_usuarios")
@requiere_rol(["Administrador"])
def desactivar_usuarios():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id_usuario, u.nombre, r.nombre_rol, e.nombre_estado
        FROM usuario u
        JOIN rol_usuario r ON u.id_rol = r.id_rol
        JOIN estado_usuario e ON u.id_estado = e.id_estado
    """)
    usuarios = cursor.fetchall()
    conn.close()

    return render_template("desactivar_usuarios.html", usuarios=usuarios)
# ----------------------------
# CAMBIAR ESTADO DEL USUARIO
# ----------------------------
@app.route("/cambiar_estado_usuario", methods=["POST"])
@requiere_rol(["Administrador"])
def cambiar_estado_usuario():
    id_usuario = request.form["id_usuario"]
    nuevo_estado = request.form["nuevo_estado"]

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("UPDATE usuario SET id_estado = ? WHERE id_usuario = ?", (nuevo_estado, id_usuario))
    conn.commit()
    conn.close()

    return redirect("/desactivar_usuarios")
# ----------------------------
# MODIFICAR ROL (solo Administrador)
# ----------------------------
@app.route("/modificar_rol")
@requiere_rol(["Administrador"])
def modificar_rol():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id_usuario, u.nombre, r.nombre_rol
        FROM usuario u
        JOIN rol_usuario r ON u.id_rol = r.id_rol
    """)
    usuarios = cursor.fetchall()
    conn.close()
    return render_template("modificar_rol.html", usuarios=usuarios)

# ----------------------------
# CAMBIAR ROL DEL USUARIO
# ----------------------------
@app.route("/cambiar_rol_usuario", methods=["POST"])
@requiere_rol(["Administrador"])
def cambiar_rol_usuario():
    id_usuario = request.form["id_usuario"]
    nuevo_rol = request.form["nuevo_rol"]

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE usuario
        SET id_rol = ?
        WHERE id_usuario = ?
    """, (nuevo_rol, id_usuario))
    conn.commit()
    conn.close()

    return redirect("/modificar_rol")

# ----------------------------
# CAMBIAR NOMBRE Y CONTRASEÑA (solo Administrador)
# ----------------------------
@app.route("/cambiar_datos_usuario", methods=["GET", "POST"])
@requiere_rol(["Administrador"])
def cambiar_datos_usuario():
    conn = obtener_conexion()
    cursor = conn.cursor()

    # Traer todos los usuarios para el listado
    cursor.execute("SELECT id_usuario, nombre FROM usuario")
    lista_usuarios = cursor.fetchall()

    datos_usuario = {}
    mensaje = ""

    if request.method == "POST":
        id_usuario = request.form["id_usuario"]
        nuevo_usuario = request.form["nuevo_usuario"].strip()
        nueva_contrasena = request.form["nueva_contrasena"].strip()

        # Obtener datos actuales
        cursor.execute("SELECT nombre, contrasena FROM usuario WHERE id_usuario = ?", id_usuario)
        resultado = cursor.fetchone()

        if resultado:
            nombre_actual, contrasena_actual = resultado
            datos_usuario = {
                "id_usuario": id_usuario,
                "nombre": nombre_actual,
                "contrasena": contrasena_actual
            }

            # Actualizar si hay cambios
            if nuevo_usuario and nuevo_usuario != nombre_actual:
                cursor.execute("UPDATE usuario SET nombre = ? WHERE id_usuario = ?", nuevo_usuario, id_usuario)

            if nueva_contrasena and nueva_contrasena != contrasena_actual:
                cursor.execute("UPDATE usuario SET contrasena = ? WHERE id_usuario = ?", nueva_contrasena, id_usuario)

            conn.commit()
            mensaje = "Datos actualizados correctamente."

    conn.close()
    return render_template("cambiar_datos_usuario.html", lista_usuarios=lista_usuarios, datos_usuario=datos_usuario, mensaje=mensaje)

# ----------------------------
# RUTA Transportes
# ----------------------------
@app.route("/transportes")
@requiere_rol(["Administrador", "Jefe_Transporte"])
def transportes():
    return render_template("Departamento de Transportes - Mantenimiento Vehículos.html")

# ----------------------------
# RUTA Tesoreria
# ----------------------------
@app.route("/tesoreria")
@requiere_rol(["Administrador","Jefe_Tesorería"])
def tesoreria():
    return render_template("Tesoreria_PaginaPrincipal.html")

# ----------------------------
# RUTA Menu-Inventario/Producto
# ----------------------------
@app.route("/Menu-Inventario/Producto")
@requiere_rol(["Administrador", "Asistente_perfileria", "Jefe_Perfileria"])
def menu_inventario_producto():
    return render_template("Menu-Inventario-Producto.html")


# ----------------------------
# RUTA Reportes/Usuarios
# ----------------------------
@app.route("/Reportes/Usuarios")
@requiere_rol(["Administrador", "Jefe_Perfileria"])
def reportes_usuarios():
    conn = obtener_conexion()
    cursor = conn.cursor()

    # 🔹 Filtros desde la URL
    nombre = request.args.get("nombre", "")
    estado = request.args.get("estado", "")
    rol = request.args.get("rol", "")

    query = "SELECT * FROM vw_reporte_usuarios WHERE 1=1"
    params = []

    if nombre:
        query += " AND usuario LIKE ?"
        params.append(f"%{nombre}%")

    if estado:
        query += " AND estado = ?"
        params.append(estado)

    if rol:
        query += " AND nombre_rol = ?"
        params.append(rol)

    cursor.execute(query, params)
    columns = [col[0] for col in cursor.description]
    data = [dict(zip(columns, row)) for row in cursor.fetchall()]

    # Traer lista de roles para el filtro
    cursor.execute("SELECT nombre_rol FROM rol_usuario")
    roles = [dict(nombre_rol=r[0]) for r in cursor.fetchall()]

    conn.close()
    return render_template("reportes_usuarios.html", reporte_usuarios=data, roles=roles)
# ==========================
# EXPORTAR A EXCEL
# ==========================
@reportes_bp.route('/Reportes/Usuarios/export/excel')
def export_excel():
    conn = obtener_conexion()  # ⚠️ Usas tu función de apy.py
    query = """
        SELECT 
            id_usuario,
            usuario,
            nombre_rol,
            estado,
            sesiones_totales,
            primera_sesion,
            ultima_sesion
        FROM dbo.vw_reporte_usuarios
        ORDER BY id_usuario
    """
    df = pd.read_sql(query, conn)
    conn.close()

    output = io.BytesIO()

    # ✅ Intentar con xlsxwriter, si no existe, usar openpyxl
    try:
        with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
            df.to_excel(writer, sheet_name="Usuarios", index=False)
    except ModuleNotFoundError:
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="Usuarios", index=False)

    output.seek(0)
    return send_file(
        output,
        as_attachment=True,
        download_name="Reporte_Usuarios.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

# ==========================
# EXPORTAR A PDF
# ==========================
from flask import send_file
from fpdf import FPDF
import io

@reportes_bp.route('/Reportes/Usuarios/export/pdf')
def export_pdf():
    conn = obtener_conexion()
    query = """
        SELECT 
            id_usuario,
            usuario,
            nombre_rol,
            estado,
            sesiones_totales,
            primera_sesion,
            ultima_sesion
        FROM dbo.vw_reporte_usuarios
        ORDER BY id_usuario
    """
    cursor = conn.cursor()
    cursor.execute(query)
    rows = cursor.fetchall()
    columns = [desc[0] for desc in cursor.description]
    conn.close()

    # Crear PDF en horizontal
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()

    # =======================
    # Título
    # =======================
    pdf.set_font("Arial", "B", 14)
    pdf.cell(0, 12, txt="Reporte General de Usuarios", ln=True, align="C")
    pdf.ln(6)

    # =======================
    # Tabla con ancho dinámico
    # =======================
    table_width = pdf.w - 20   # ancho de la tabla (con márgenes)
    col_width = table_width / len(columns)

    # Encabezados
    pdf.set_font("Arial", "B", 10)
    for col in columns:
        pdf.set_fill_color(220, 220, 220)  # gris claro
        pdf.cell(col_width, 10, str(col), 1, 0, "C", fill=True)
    pdf.ln()

    # Filas de datos
    pdf.set_font("Arial", size=9)
    for row in rows:
        for item in row:
            texto = str(item) if item is not None else "-"
            # recortar texto si es muy largo
            if len(texto) > 25:
                texto = texto[:22] + "..."
            pdf.cell(col_width, 8, texto, 1, 0, "C")
        pdf.ln()

    # =======================
    # Exportar en memoria
    # =======================
    pdf_data = pdf.output(dest="S")
    if isinstance(pdf_data, str):  # fpdf clásico
        pdf_data = pdf_data.encode("latin-1")

    output = io.BytesIO(pdf_data)

    # =======================
    # Devolver PDF (descarga automática)
    # =======================
    return send_file(
        output,
        as_attachment=True,   # fuerza descarga
        download_name="Reporte_Usuarios.pdf",
        mimetype="application/pdf"
    )


# ==========================
# Registrar blueprint
# ==========================
app.register_blueprint(reportes_bp)

# ----------------------------
# RUTA Reportes/Usuarios/Estadisticas
# ----------------------------
@app.route("/Reportes/Usuarios/Estadisticas")
@requiere_rol(["Administrador", "Jefe_Perfileria"])
def estadisticas_usuarios():
    return render_template("EstadisticasUsuarios.html")

# ----------------------------
# API Estadísticas de Usuarios
# ----------------------------
@app.route("/api/usuarios/estadisticas")
@requiere_rol(["Administrador", "Jefe_Perfileria"])
def api_estadisticas_usuarios():
    conn = obtener_conexion()
    cursor = conn.cursor()

    # Total usuarios
    cursor.execute("SELECT COUNT(*) FROM vw_reporte_usuarios")
    total = cursor.fetchone()[0]

    # Activos e Inactivos
    cursor.execute("""
        SELECT estado, COUNT(*) 
        FROM vw_reporte_usuarios
        GROUP BY estado
    """)
    estados = {row[0]: row[1] for row in cursor.fetchall()}
    activos = estados.get("Activo", 0)
    inactivos = estados.get("Inactivo", 0)

    # Usuarios por Rol
    cursor.execute("""
        SELECT nombre_rol, COUNT(*) 
        FROM vw_reporte_usuarios
        GROUP BY nombre_rol
    """)
    roles = {row[0]: row[1] for row in cursor.fetchall()}

    # Sesiones por Usuario
    cursor.execute("""
        SELECT usuario, sesiones_totales
        FROM vw_reporte_usuarios
    """)
    sesiones = {row[0]: row[1] for row in cursor.fetchall()}

    conn.close()

    return jsonify({
        "total": total,
        "activos": activos,
        "inactivos": inactivos,
        "roles": roles,
        "sesiones": sesiones
    })
# ----------------------------
# RUTA: Mantenimiento de Roles
# ----------------------------
@app.route("/Mantenimiento/Roles")
@requiere_rol(["Administrador"])
def mantenimiento_roles():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_rol, nombre_rol FROM rol_usuario")
    roles = [{"id_rol": r[0], "nombre_rol": r[1]} for r in cursor.fetchall()]
    conn.close()
    return render_template("mantenimiento_roles.html", roles=roles)

# ----------------------------
# RUTA: Mostrar Roles
# ----------------------------
@app.route("/roles")
@requiere_rol(["Administrador"])
def roles():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_rol, nombre_rol FROM rol_usuario")
    roles = [{"id_rol": r[0], "nombre_rol": r[1]} for r in cursor.fetchall()]
    conn.close()
    return render_template("mantenimiento_roles.html", roles=roles)

# ----------------------------
# RUTA: Crear Rol
# ----------------------------
@app.route("/roles/crear", methods=["POST"])
@requiere_rol(["Administrador"])
def crear_rol():
    nombre = request.form["nombre_rol"]

    conn = obtener_conexion()
    cursor = conn.cursor()

    # Buscar el siguiente ID disponible
    cursor.execute("SELECT ISNULL(MAX(id_rol), 0) + 1 FROM rol_usuario")
    nuevo_id = cursor.fetchone()[0]

    # Insertar con id y nombre
    cursor.execute("INSERT INTO rol_usuario (id_rol, nombre_rol) VALUES (?, ?)", (nuevo_id, nombre))
    conn.commit()
    conn.close()

    return redirect(url_for("mantenimiento_roles"))


# ----------------------------
# RUTA: Eliminar Rol
# ----------------------------
@app.route("/roles/eliminar/<int:id_rol>", methods=["POST"])
@requiere_rol(["Administrador"])
def eliminar_rol(id_rol):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM rol_usuario WHERE id_rol = ?", (id_rol,))
    conn.commit()
    conn.close()
    return redirect(url_for("roles"))

# ----------------------------
# RUTA: Editar Rol
# ----------------------------
@app.route("/roles/editar/<int:id_rol>", methods=["POST"])
@requiere_rol(["Administrador"])
def editar_rol(id_rol):
    nuevo_nombre = request.form["nombre_rol"]

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("UPDATE rol_usuario SET nombre_rol = ? WHERE id_rol = ?", (nuevo_nombre, id_rol))
    conn.commit()
    conn.close()

    return redirect(url_for("mantenimiento_roles"))

# ----------------------------
# RUTA: Mostrar Estados
# ----------------------------
@app.route("/estados")
@requiere_rol(["Administrador"])
def mantenimiento_estados():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_estado, nombre_estado FROM estado_usuario")
    estados = [{"id_estado": e[0], "nombre_estado": e[1]} for e in cursor.fetchall()]
    conn.close()
    return render_template("mantenimiento_estados.html", estados=estados)

# ----------------------------
# RUTA: Mostrar Estados
# ----------------------------
@app.route("/estados")
@requiere_rol(["Administrador"])
def estados():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_estado, nombre_estado FROM estado_usuario")
    estados = [{"id_estado": e[0], "nombre_estado": e[1]} for e in cursor.fetchall()]
    conn.close()
    return render_template("mantenimiento_estados.html", estados=estados)


# ----------------------------
# RUTA: Crear Estado
# ----------------------------
@app.route("/estados/crear", methods=["POST"])
@requiere_rol(["Administrador"])
def crear_estado():
    nombre = request.form["nombre_estado"]

    conn = obtener_conexion()
    cursor = conn.cursor()

    # Buscar el siguiente ID disponible
    cursor.execute("SELECT ISNULL(MAX(id_estado), 0) + 1 FROM estado_usuario")
    nuevo_id = cursor.fetchone()[0]

    # Insertar con id y nombre
    cursor.execute("INSERT INTO estado_usuario (id_estado, nombre_estado) VALUES (?, ?)", (nuevo_id, nombre))
    conn.commit()
    conn.close()

    return redirect(url_for("estados"))


# ----------------------------
# RUTA: Eliminar Estado
# ----------------------------
@app.route("/estados/eliminar/<int:id_estado>", methods=["POST"])
@requiere_rol(["Administrador"])
def eliminar_estado(id_estado):
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM estado_usuario WHERE id_estado = ?", (id_estado,))
    conn.commit()
    conn.close()
    return redirect(url_for("estados"))


# ----------------------------
# RUTA: Editar Estado
# ----------------------------
@app.route("/estados/editar/<int:id_estado>", methods=["POST"])
@requiere_rol(["Administrador"])
def editar_estado(id_estado):
    nuevo_nombre = request.form["nombre_estado"]

    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("UPDATE estado_usuario SET nombre_estado = ? WHERE id_estado = ?", (nuevo_nombre, id_estado))
    conn.commit()
    conn.close()

    return redirect(url_for("estados"))



# ----------------------------
# RUTA Productos
# ----------------------------
@app.route("/productos")
def productos():
    q = request.args.get("q", "").strip()
    estado = request.args.get("estado", "").strip()
    peso = request.args.get("peso", "").strip()

    conn = obtener_conexion()
    cursor = conn.cursor()

    # Catálogos (para los filtros)
    cursor.execute("SELECT id_estado, nombre_estado FROM EstadoProducto")
    estados = [dict(id_estado=row[0], nombre_estado=row[1]) for row in cursor.fetchall()]

    cursor.execute("SELECT id_peso, nombre_peso FROM UnidadPeso")
    pesos = [dict(id_peso=row[0], nombre_peso=row[1]) for row in cursor.fetchall()]

    # Consulta dinámica sobre la vista
    query = """
        SELECT id_producto, codigo, nombre_material, tipo, textura, medida, calibre_grosor,
               precio_venta_unitario, UnidadPeso, EstadoProducto
        FROM vw_productos_detalle
        WHERE 1=1
    """
    params = []

    if q:
        query += " AND (codigo LIKE ? OR nombre_material LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%"])

    if estado:
        query += " AND EstadoProducto = ?"
        params.append(estado)

    if peso:
        query += " AND UnidadPeso = ?"
        params.append(peso)

    cursor.execute(query, params)
    columnas = [col[0] for col in cursor.description]
    productos = [dict(zip(columnas, row)) for row in cursor.fetchall()]

    conn.close()
    return render_template(
        "Productos-Inventario.html",
        productos=productos,
        estados=estados,
        pesos=pesos
    )
# ----------------------------
# RUTA Registro de Producto
# ----------------------------
@app.route("/Registro-Producto")
def registro_productos():
    conn = obtener_conexion()
    cursor = conn.cursor()
    cursor.execute("SELECT id_estado, nombre_estado FROM EstadoProducto")
    estados = cursor.fetchall()
    cursor.execute("SELECT id_peso, nombre_peso FROM UnidadPeso")
    unidades = cursor.fetchall()
    conn.close()
    return render_template("registro_productos.html", estados=estados, unidades=unidades)
# ----------------------------
# RUTA Guardar Producto
# ----------------------------
@app.route("/guardar_producto", methods=["POST"])
def guardar_producto():
    codigo = request.form["codigo"]
    nombre_material = request.form["nombre_material"]
    tipo = request.form["tipo"]
    textura = request.form["textura"]
    medida = request.form["medida"]
    calibre_grosor = request.form["calibre_grosor"]
    precio_venta_unitario = request.form["precio_venta_unitario"]
    id_peso = request.form["UnidadPeso"]
    id_estado = request.form["EstadoProducto"]

    conn = obtener_conexion()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO Producto
        (codigo, nombre_material, tipo, textura, medida, calibre_grosor, precio_venta_unitario, UnidadPeso, EstadoProducto)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (codigo, nombre_material, tipo, textura, medida, calibre_grosor, precio_venta_unitario, id_peso, id_estado))

    conn.commit()
    conn.close()

    # Redirigir al inventario después de registrar
    return redirect(url_for("productos"))
# ----------------------------
# RUTA Editar Producto
# ----------------------------
@app.route("/editar_producto/<int:id_producto>")
def editar_producto(id_producto):
    conn = obtener_conexion()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM Producto WHERE id_producto = ?", (id_producto,))
    producto = cursor.fetchone()

    cursor.execute("SELECT id_estado, nombre_estado FROM EstadoProducto")
    estados = cursor.fetchall()
    cursor.execute("SELECT id_peso, nombre_peso FROM UnidadPeso")
    unidades = cursor.fetchall()

    conn.close()

    return render_template("registro_productos.html", producto=producto, estados=estados, unidades=unidades)

# ----------------------------
# RUTA Actualizar Producto
# ----------------------------
@app.route("/actualizar_producto/<int:id_producto>", methods=["POST"])
def actualizar_producto(id_producto):
    codigo = request.form["codigo"]
    nombre_material = request.form["nombre_material"]
    tipo = request.form["tipo"]
    textura = request.form["textura"]
    medida = request.form["medida"]
    calibre_grosor = request.form["calibre_grosor"]
    precio_venta_unitario = request.form["precio_venta_unitario"]
    id_peso = request.form["UnidadPeso"]
    id_estado = request.form["EstadoProducto"]

    conn = obtener_conexion()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE Producto
        SET codigo = ?, nombre_material = ?, tipo = ?, textura = ?, medida = ?, calibre_grosor = ?, 
            precio_venta_unitario = ?, UnidadPeso = ?, EstadoProducto = ?
        WHERE id_producto = ?
    """, (codigo, nombre_material, tipo, textura, medida, calibre_grosor,
          precio_venta_unitario, id_peso, id_estado, id_producto))

    conn.commit()
    conn.close()

    return redirect(url_for("productos"))
# ----------------------------
# RUTA Eliminar Producto
# ----------------------------
@app.route("/eliminar_producto/<int:id_producto>")
def eliminar_producto(id_producto):
    conn = obtener_conexion()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM Producto WHERE id_producto = ?", (id_producto,))
    conn.commit()
    conn.close()

    return redirect(url_for("productos"))


# ----------------------------
# INICIAR SERVIDOR
# ----------------------------
if __name__ == '__main__':
    import socket
    # Obtener la IP local automáticamente
    ip_local = socket.gethostbyname(socket.gethostname())
    print(f"🚀 Servidor corriendo en: http://{ip_local}:5000/")
    app.run(host="0.0.0.0", port=5000, debug=True)
