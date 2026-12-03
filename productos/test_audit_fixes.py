"""Tests de regresión para la auditoría de seguridad, BD, API y facturación."""
from io import BytesIO
import os
import subprocess
import sys
import pytest
from decimal import Decimal
from django.contrib.auth.models import User
from django.urls import reverse
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.test import APITestCase

from productos.models import Producto, Proveedor, Venta, Pedido
from productos.fe.servicios import crear_factura


@pytest.mark.django_db
class JwtRefreshRotationTests(APITestCase):
    def test_refresh_sin_auth_header_rota_y_blacklista_anterior(self):
        User.objects.create_user('refuser', 'ref@test.com', 'pass12345')
        login = self.client.post(
            reverse('productos:api_login'),
            {'username': 'refuser', 'password': 'pass12345'},
            format='json',
        )
        assert login.status_code == status.HTTP_200_OK
        old_refresh = login.data['data']['refresh']

        # El cliente no envía Authorization header (token expirado en el navegador)
        self.client.credentials()
        r1 = self.client.post(
            reverse('productos:api_refresh'),
            {'refresh': old_refresh},
            format='json',
        )
        assert r1.status_code == status.HTTP_200_OK, r1.content[:500]
        new_access = r1.data['data']['access']
        new_refresh = r1.data['data']['refresh']
        assert new_access
        assert new_refresh
        assert new_refresh != old_refresh

        # Reusar el refresh anterior debe fallar porque fue blacklisteado
        r2 = self.client.post(
            reverse('productos:api_refresh'),
            {'refresh': old_refresh},
            format='json',
        )
        assert r2.status_code == status.HTTP_401_UNAUTHORIZED

        # El nuevo access token funciona
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {new_access}')
        me = self.client.get(reverse('productos:api_me'))
        assert me.status_code == status.HTTP_200_OK


@pytest.mark.django_db
class MasVendidosValidationTests(APITestCase):
    def setUp(self):
        User.objects.create_user('repuser', 'rep@test.com', 'pass12345')
        login = self.client.post(
            reverse('productos:api_login'),
            {'username': 'repuser', 'password': 'pass12345'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['data']['access']}"
        )

    def test_top_no_numerico_retorna_400(self):
        resp = self.client.get(reverse('productos:api_reporte_mas_vendidos') + '?top=abc')
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_top_acotado_a_100(self):
        resp = self.client.get(reverse('productos:api_reporte_mas_vendidos') + '?top=500')
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data['data']['filtros']['top'] == 100


@pytest.mark.django_db
class PedidoCreateApiTests(APITestCase):
    def setUp(self):
        User.objects.create_user('peduser', 'ped@test.com', 'pass12345')
        login = self.client.post(
            reverse('productos:api_login'),
            {'username': 'peduser', 'password': 'pass12345'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['data']['access']}"
        )
        self.prov = Proveedor.objects.create(
            razon_social='Prov Ped', nit='900.000.090-1', categoria='Insumos',
            contacto='T', telefono='3001110000', email='ped@test.com',
        )
        self.prod = Producto.objects.create(
            nombre='Prod Ped', categoria='Insumos', precio=1000,
            cantidad=10, stock_min=2, proveedor=self.prov,
        )

    def test_crear_dos_pedidos_genera_numero_orden_unico(self):
        url = reverse('productos:api_pedidos_list', args=[self.prov.id])
        payload = {
            'detalles': [
                {'producto': self.prod.id, 'cantidad': 2, 'precio_unitario': '1000.00'}
            ]
        }
        r1 = self.client.post(url, payload, format='json')
        r2 = self.client.post(url, payload, format='json')
        assert r1.status_code == status.HTTP_201_CREATED, r1.content[:500]
        assert r2.status_code == status.HTTP_201_CREATED, r2.content[:500]
        n1 = r1.data['data']['numero_orden']
        n2 = r2.data['data']['numero_orden']
        assert n1.startswith('PO-')
        assert n2.startswith('PO-')
        assert n1 != n2
        assert Pedido.objects.count() == 2

    def test_pedido_sin_detalles_retorna_400(self):
        url = reverse('productos:api_pedidos_list', args=[self.prov.id])
        resp = self.client.post(url, {'detalles': []}, format='json')
        assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class FacturacionHardeningTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('fachard', 'fh@test.com', 'pass12345')
        login = self.client.post(
            reverse('productos:api_login'),
            {'username': 'fachard', 'password': 'pass12345'},
            format='json',
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {login.data['data']['access']}"
        )
        self.prov = Proveedor.objects.create(
            razon_social='Prov FH', nit='900.000.091-1', categoria='Insumos',
            contacto='T', telefono='3001110000', email='fh@test.com',
        )
        self.prod = Producto.objects.create(
            nombre='=CMD|"/C calc"!A0', categoria='Insumos', precio=Decimal('10000.00'),
            cantidad=10, stock_min=2, proveedor=self.prov,
        )

    def _crear_venta(self, num='V-FH-1'):
        from productos.models import DetalleVenta
        venta = Venta.objects.create(numero_factura=num, creado_por=self.user)
        DetalleVenta.objects.create(
            venta=venta, producto=self.prod, cantidad=2, precio_unitario=Decimal('10000.00')
        )
        venta.calcular_total()
        return venta

    def test_descuento_negativo_o_mayor_subtotal_rechazado(self):
        v1 = self._crear_venta('V-FH-NEG')
        with pytest.raises(ValueError, match='negativo'):
            crear_factura(v1, cliente_nombre='C', cliente_documento='1', descuento=-10)

        v2 = self._crear_venta('V-FH-MAX')
        resp = self.client.post(
            reverse('productos:api_facturar_venta', args=[v2.id]),
            {'cliente_nombre': 'C', 'cliente_documento': '1', 'descuento': '999999'},
            format='json',
        )
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_pdf_escapa_caracteres_xml_en_cliente(self):
        venta = self._crear_venta('V-FH-XML')
        fac = crear_factura(
            venta,
            cliente_nombre='A & B <Corp>',
            cliente_documento='900111222',
        )
        resp = self.client.get(reverse('productos:api_factura_pdf', args=[fac.id]))
        assert resp.status_code == status.HTTP_200_OK
        assert resp['Content-Type'] == 'application/pdf'

    def test_excel_neutraliza_formula_injection(self):
        resp = self.client.get(
            reverse('productos:api_exportar_excel', args=['inventario'])
        )
        assert resp.status_code == status.HTTP_200_OK
        wb = load_workbook(BytesIO(resp.content))
        ws = wb.active
        cell_val = ws.cell(row=2, column=1).value
        assert isinstance(cell_val, str)
        assert cell_val.startswith("'=CMD"), cell_val


def test_settings_construye_config_postgresql():
    env = os.environ.copy()
    env.update({
        'DEBUG': 'True',
        'DB_ENGINE': 'django.db.backends.postgresql',
        'DB_NAME': 'invenxis_pg',
        'DB_USER': 'pguser',
        'DB_PASSWORD': 'pgsecret',
        'DB_HOST': 'db',
        'DB_PORT': '5432',
    })
    out = subprocess.check_output(
        [
            sys.executable,
            '-c',
            (
                'import json; from config import settings; '
                'd = settings.DATABASES["default"]; '
                'print(json.dumps({k: str(v) for k, v in d.items()}))'
            ),
        ],
        env=env,
        text=True,
    )
    import json
    cfg = json.loads(out.strip())
    assert cfg['ENGINE'] == 'django.db.backends.postgresql'
    assert cfg['NAME'] == 'invenxis_pg'
    assert cfg['USER'] == 'pguser'
    assert cfg['PASSWORD'] == 'pgsecret'
    assert cfg['HOST'] == 'db'
    assert cfg['PORT'] == '5432'
