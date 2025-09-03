import pyodbc

def obtener_conexion():
    try:
        conexion = pyodbc.connect(
            'DRIVER={SQL Server};'
            'SERVER=DESKTOP-DCH3AUV\\SQLEXPRESS;'
            'DATABASE=BaseProyectoFinal;'
            'Trusted_Connection=yes;'
        )
        return conexion
    except Exception as e:
        print("❌ Error al conectar con SQL Server:", e)
        return None
