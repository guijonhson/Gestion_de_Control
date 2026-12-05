from datetime import date

from app.config.database import db
from app.models import Gasto, Inventario, RegistroGanadero


def _datos(finca, **extra):
    datos = {
        'fecha': date.today().isoformat(),
        'id_finca': str(finca.id),
        'tipo_evento': 'vacunacion',
        'producto_nombre': 'Vacuna aftosa',
        'cantidad': '1',
        'unidad_medida': 'dosis',
        'costo': '0',
        'responsable': 'Encargado de campo',
    }
    datos.update(extra)
    return datos


def _inventario(finca, producto, cantidad=10, unidad='kg'):
    inventario = Inventario(
        id_producto=producto.id,
        id_finca=finca.id,
        cantidad=cantidad,
        unidad_medida=unidad,
        stock_minimo=1,
        costo_unitario=5,
    )
    db.session.add(inventario)
    db.session.commit()
    return inventario


def test_registro_ganadero_sin_costo_no_genera_gasto(client, fabrica, login):
    usuario = fabrica.productor(correo='gan-sin@example.com')
    finca = fabrica.finca(usuario.productor)
    login('gan-sin@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(finca),
        follow_redirects=True,
    )

    assert 'creado exitosamente' in respuesta.get_data(as_text=True)
    registro = RegistroGanadero.query.one()
    assert registro.costo == 0
    assert registro.destino_costo == 'ninguno'
    assert registro.id_gasto is None
    assert Gasto.query.count() == 0

    listado = client.get('/registro-ganadero/')
    assert listado.status_code == 200
    assert 'Vacuna aftosa' in listado.get_data(as_text=True)


def test_registro_ganadero_costo_en_gastos_y_reversion(client, fabrica, login):
    usuario = fabrica.productor(correo='gan-gasto@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('gan-gasto@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(
            finca,
            costo='25.50',
            destino_costo='gasto',
            id_aplicador=str(aplicador.id),
            responsable='',
        ),
        follow_redirects=True,
    )

    assert 'creado exitosamente' in respuesta.get_data(as_text=True)
    registro = RegistroGanadero.query.one()
    gasto = Gasto.query.one()
    assert gasto.tipo_gasto == 'otro'
    assert gasto.monto == 25.5
    assert gasto.id_finca == finca.id
    assert gasto.responsable == aplicador.nombre
    assert 'Registro Ganadero' in gasto.descripcion
    assert 'Vacuna aftosa' in gasto.descripcion
    assert registro.id_gasto == gasto.id
    assert registro.responsable == aplicador.nombre

    client.post(
        f'/registro-ganadero/eliminar/{registro.id}',
        follow_redirects=True,
    )
    assert RegistroGanadero.query.count() == 0
    assert Gasto.query.count() == 0


def test_registro_ganadero_descuenta_y_restaura_inventario(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-inv@example.com')
    finca = fabrica.finca(usuario.productor)
    producto = fabrica.producto()
    inventario = _inventario(finca, producto, cantidad=10, unidad='kg')
    login('gan-inv@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(
            finca,
            id_producto=str(producto.id),
            producto_nombre='',
            cantidad='3',
            unidad_medida='kg',
            costo='15',
            destino_costo='inventario',
        ),
        follow_redirects=True,
    )

    assert 'creado exitosamente' in respuesta.get_data(as_text=True)
    registro = RegistroGanadero.query.one()
    assert registro.id_inventario == inventario.id
    assert registro.id_gasto is None
    assert Gasto.query.count() == 0

    db.session.expire_all()
    inventario = db.session.get(Inventario, inventario.id)
    assert inventario.cantidad == 7

    client.post(
        f'/registro-ganadero/eliminar/{registro.id}',
        follow_redirects=True,
    )
    assert RegistroGanadero.query.count() == 0

    db.session.expire_all()
    inventario = db.session.get(Inventario, inventario.id)
    assert inventario.cantidad == 10


def test_registro_ganadero_rechaza_stock_insuficiente(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-stock@example.com')
    finca = fabrica.finca(usuario.productor)
    producto = fabrica.producto()
    inventario = _inventario(finca, producto, cantidad=1, unidad='kg')
    login('gan-stock@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(
            finca,
            id_producto=str(producto.id),
            cantidad='5',
            unidad_medida='kg',
            costo='15',
            destino_costo='inventario',
        ),
        follow_redirects=True,
    )

    assert 'suficiente stock' in respuesta.get_data(as_text=True)
    assert RegistroGanadero.query.count() == 0
    assert Gasto.query.count() == 0

    db.session.expire_all()
    inventario = db.session.get(Inventario, inventario.id)
    assert inventario.cantidad == 1


def test_registro_ganadero_rechaza_unidad_distinta_al_inventario(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-unidad@example.com')
    finca = fabrica.finca(usuario.productor)
    producto = fabrica.producto()
    inventario = _inventario(finca, producto, cantidad=10, unidad='litros')
    login('gan-unidad@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(
            finca,
            id_producto=str(producto.id),
            cantidad='2',
            unidad_medida='kg',
            costo='10',
            destino_costo='inventario',
        ),
        follow_redirects=True,
    )

    assert 'no coincide con la del inventario' in respuesta.get_data(
        as_text=True
    )
    assert RegistroGanadero.query.count() == 0

    db.session.expire_all()
    inventario = db.session.get(Inventario, inventario.id)
    assert inventario.cantidad == 10


def test_registro_ganadero_rechaza_parcela_de_otra_finca(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-finca@example.com')
    finca = fabrica.finca(usuario.productor)
    otra_finca = fabrica.finca(usuario.productor)
    parcela_otra = fabrica.parcela(otra_finca)
    login('gan-finca@example.com')

    respuesta = client.post(
        '/registro-ganadero/crear',
        data=_datos(finca, id_parcela=str(parcela_otra.id)),
        follow_redirects=True,
    )

    assert 'no pertenece a la finca' in respuesta.get_data(as_text=True)
    assert RegistroGanadero.query.count() == 0


def test_registro_ganadero_exige_o_toma_el_responsable(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-resp@example.com')
    finca = fabrica.finca(usuario.productor)
    aplicador = fabrica.aplicador(usuario.productor)
    login('gan-resp@example.com')

    sin_responsable = client.post(
        '/registro-ganadero/crear',
        data=_datos(finca, responsable=''),
        follow_redirects=True,
    )
    assert 'Indica el responsable' in sin_responsable.get_data(as_text=True)
    assert RegistroGanadero.query.count() == 0

    client.post(
        '/registro-ganadero/crear',
        data=_datos(finca, id_aplicador=str(aplicador.id), responsable=''),
        follow_redirects=True,
    )
    registro = RegistroGanadero.query.one()
    assert registro.id_aplicador == aplicador.id
    assert registro.responsable == aplicador.nombre


def test_registro_ganadero_usa_nombre_del_producto_del_catalogo(
    client, fabrica, login
):
    usuario = fabrica.productor(correo='gan-producto@example.com')
    finca = fabrica.finca(usuario.productor)
    producto = fabrica.producto()
    login('gan-producto@example.com')

    client.post(
        '/registro-ganadero/crear',
        data=_datos(
            finca,
            id_producto=str(producto.id),
            producto_nombre='',
        ),
        follow_redirects=True,
    )

    registro = RegistroGanadero.query.one()
    assert registro.id_producto == producto.id
    assert registro.producto_nombre == producto.nombre_producto


def test_registro_ganadero_detalle_y_listado(client, fabrica, login):
    usuario = fabrica.productor(correo='gan-ver@example.com')
    finca = fabrica.finca(usuario.productor)
    registro = fabrica.registro_ganadero(
        finca, grupo_animales='Lote de vacas en producción'
    )
    login('gan-ver@example.com')

    listado = client.get('/registro-ganadero/')
    assert listado.status_code == 200
    texto = listado.get_data(as_text=True)
    assert 'Vacuna de prueba' in texto
    assert 'Lote de vacas en producción' in texto

    detalle = client.get(f'/registro-ganadero/ver/{registro.id}')
    assert detalle.status_code == 200
    texto_detalle = detalle.get_data(as_text=True)
    assert 'Vacuna de prueba' in texto_detalle
    assert 'Lote de vacas en producción' in texto_detalle


def test_registro_ganadero_aislado_entre_productores(
    client, fabrica, login
):
    usuario1 = fabrica.productor(correo='gan-iso1@example.com', rol='cliente')
    usuario2 = fabrica.productor(correo='gan-iso2@example.com', rol='cliente')
    finca2 = fabrica.finca(usuario2.productor)
    registro2 = fabrica.registro_ganadero(finca2)
    login('gan-iso1@example.com')

    assert client.get(
        f'/registro-ganadero/ver/{registro2.id}'
    ).status_code == 404
    assert client.post(
        f'/registro-ganadero/eliminar/{registro2.id}'
    ).status_code == 404
    assert db.session.get(RegistroGanadero, registro2.id) is not None
