"""Pruebas de seguridad de la API. No usan base de datos real: se reemplazan
las funciones de acceso a datos por versiones falsas."""

import os

os.environ["JWT_SECRET_KEY"] = "x" * 48
os.environ["BOOTSTRAP_TOKEN"] = "bootstrap-secreto-de-prueba-1234567890"
os.environ["ENTORNO"] = "produccion"

import pytest
from fastapi.testclient import TestClient

import admin_central.rutas as rutas_admin
import auth.limitador as limitador
import auth.rutas as rutas_auth
from app import app
from auth.seguridad import crear_token, crear_token_reset, hashear_password

cliente = TestClient(app)
PASS_HASH = hashear_password("clave-correcta-123")
USUARIO = {
    "id": "u1", "empresa_id": "e1", "nombre": "Ana", "email": "ana@x.cl",
    "password_hash": PASS_HASH, "rol": "admin", "empresa_activa": True,
}


@pytest.fixture(autouse=True)
def limpiar_limitadores():
    limitador.limite_por_cuenta._eventos.clear()
    limitador.limite_por_ip._eventos.clear()
    yield


def test_bootstrap_sin_token_no_existe(monkeypatch):
    monkeypatch.setattr(rutas_admin, "contar_administradores_centrales", lambda: 0)
    r = cliente.post("/admin-central/bootstrap", json={"nombre": "Jorge", "email": "a@b.cl", "password": "una-clave-larga-1"})
    assert r.status_code == 404


def test_bootstrap_con_token_incorrecto(monkeypatch):
    monkeypatch.setattr(rutas_admin, "contar_administradores_centrales", lambda: 0)
    r = cliente.post(
        "/admin-central/bootstrap", headers={"X-Bootstrap-Token": "otro"},
        json={"nombre": "Jorge", "email": "a@b.cl", "password": "una-clave-larga-1"},
    )
    assert r.status_code == 404


def test_bootstrap_con_token_correcto_crea_admin(monkeypatch):
    monkeypatch.setattr(rutas_admin, "contar_administradores_centrales", lambda: 0)
    monkeypatch.setattr(rutas_admin, "crear_administrador_central", lambda **k: {"id": "a1", "nombre": k["nombre"]})
    r = cliente.post(
        "/admin-central/bootstrap", headers={"X-Bootstrap-Token": os.environ["BOOTSTRAP_TOKEN"]},
        json={"nombre": "Jorge", "email": "a@b.cl", "password": "una-clave-larga-1"},
    )
    assert r.status_code == 201


def test_login_se_bloquea_tras_demasiados_fallos(monkeypatch):
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_email", lambda e: USUARIO)
    codigos = [
        cliente.post("/auth/login", json={"email": "ana@x.cl", "password": "mala"}).status_code
        for _ in range(10)
    ]
    assert codigos[:8] == [401] * 8
    assert codigos[8] == 429


def test_login_correcto_funciona(monkeypatch):
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_email", lambda e: USUARIO)
    r = cliente.post("/auth/login", json={"email": "ana@x.cl", "password": "clave-correcta-123"})
    assert r.status_code == 200 and r.json()["access_token"]


def test_docs_y_openapi_ocultos_en_produccion():
    assert cliente.get("/docs").status_code == 404
    assert cliente.get("/openapi.json").status_code == 404


def test_db_check_no_filtra_detalles(monkeypatch):
    import app as modulo

    def falla():
        raise RuntimeError("password authentication failed for user postgres@db.secreto.supabase.co")

    monkeypatch.setattr(modulo, "contar_empresas", falla)
    r = cliente.get("/db-check")
    assert r.status_code == 503
    assert "supabase" not in r.text and "postgres" not in r.text


def test_cabeceras_de_seguridad():
    r = cliente.get("/salud")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_token_de_sesion_de_empresa_desactivada_se_rechaza(monkeypatch):
    token = crear_token({"sub": "u1", "empresa_id": "e1", "rol": "admin"})
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_id", lambda i: {**USUARIO, "empresa_activa": False})
    r = cliente.get("/auth/yo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_rol_empleado_no_puede_editar_catalogo(monkeypatch):
    token = crear_token({"sub": "u1", "empresa_id": "e1", "rol": "admin"})  # el rol del token se ignora
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_id", lambda i: {**USUARIO, "rol": "empleado"})
    r = cliente.post(
        "/catalogo/metales", headers={"Authorization": f"Bearer {token}"},
        json={"nombre": "Oro", "densidad": 0.0148, "precio_por_gramo": 1000},
    )
    assert r.status_code == 403


def test_token_de_reseteo_no_sirve_como_sesion(monkeypatch):
    token = crear_token_reset("u1", PASS_HASH)
    r = cliente.get("/auth/yo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_reseteo_de_un_solo_uso(monkeypatch):
    estado = {"hash": PASS_HASH}
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_id", lambda i: {**USUARIO, "password_hash": estado["hash"]})
    monkeypatch.setattr(rutas_auth, "actualizar_password_usuario", lambda uid, h: estado.update(hash=h) or True)
    token = crear_token_reset("u1", PASS_HASH)

    r1 = cliente.post("/auth/restablecer-password", json={"token": token, "password_nueva": "otra-clave-larga-9"})
    assert r1.status_code == 200
    r2 = cliente.post("/auth/restablecer-password", json={"token": token, "password_nueva": "tercera-clave-larga-9"})
    assert r2.status_code == 400  # el mismo enlace ya no sirve


def test_olvide_password_no_cambia_la_clave_ni_revela_cuentas(monkeypatch):
    cambios = []
    enviados = []
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_email", lambda e: USUARIO if e == "ana@x.cl" else None)
    monkeypatch.setattr(rutas_auth, "actualizar_password_usuario", lambda *a: cambios.append(a))
    monkeypatch.setattr(rutas_auth, "enviar_correo", lambda **k: enviados.append(k))
    r1 = cliente.post("/auth/olvide-password", json={"email": "ana@x.cl"})
    r2 = cliente.post("/auth/olvide-password", json={"email": "nadie@x.cl"})
    assert r1.json() == r2.json()
    assert cambios == []  # pedir el enlace NO toca la contraseña
    assert len(enviados) == 1 and "reset=" in enviados[0]["cuerpo_html"]


def test_secreto_jwt_corto_se_rechaza(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "corta")
    with pytest.raises(RuntimeError):
        crear_token({"sub": "x"})


# ---------- sesión en cookie HttpOnly ----------

def _cliente_https():
    return TestClient(app, base_url="https://testserver")


def test_login_deja_cookie_httponly_samesite_strict(monkeypatch):
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_email", lambda e: USUARIO)
    r = _cliente_https().post("/auth/login", json={"email": "ana@x.cl", "password": "clave-correcta-123"})
    cookie = r.headers["set-cookie"].lower()
    assert "sesion=" in cookie and "httponly" in cookie and "secure" in cookie and "samesite=strict" in cookie


def test_cookie_sirve_como_sesion_y_exige_cabecera_para_escribir(monkeypatch):
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_email", lambda e: USUARIO)
    monkeypatch.setattr(rutas_auth, "obtener_usuario_por_id", lambda i: USUARIO)
    monkeypatch.setattr("catalogo.rutas.crear_metal", lambda **k: {"id": "m1", **{x: k[x] for x in ("nombre", "densidad", "precio_por_gramo")}})
    c = _cliente_https()
    c.post("/auth/login", json={"email": "ana@x.cl", "password": "clave-correcta-123"})
    assert c.get("/auth/yo").status_code == 200  # lectura con solo la cookie
    cuerpo = {"nombre": "Oro", "densidad": 0.0148, "precio_por_gramo": 1000}
    assert c.post("/catalogo/metales", json=cuerpo).status_code == 403  # sin cabecera: posible CSRF
    assert c.post("/catalogo/metales", json=cuerpo, headers={"X-Requested-With": "fetch"}).status_code == 201


def test_salir_borra_la_cookie(monkeypatch):
    r = _cliente_https().post("/auth/salir")
    assert r.status_code == 204 and "sesion=" in r.headers["set-cookie"].lower()
    assert "max-age=0" in r.headers["set-cookie"].lower()


def test_sin_sesion_es_401():
    assert _cliente_https().get("/auth/yo").status_code == 401
