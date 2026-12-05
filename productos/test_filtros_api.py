"""Contratos de los filtros de los listados.

Cada prueba reproduce un fallo real: la SPA enviaba un nombre de parámetro o
un valor de enum distinto al que leía la API, y el filtro se ignoraba en
silencio. Estas pruebas fijan el contrato para que la regresión no vuelva.
"""
import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from productos.models import Producto, Proveedor, Venta


@pytest.mark.django_db
class FiltrosApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('filtros', password='pass12345')
        self.client.force_authenticate(user=self.user)

        self.proveedor = Proveedor.objects.create(
            razon_social='Comercializadora Andina S.A.S.',
            nit='900.123.456-7',
            categoria='Insumos',
            contacto='Ana Ruiz',
            telefono='3001112233',
            email='ana@andina.test',
        )
        self.proveedor_inactivo = Proveedor.objects.create(
            razon_social='Distribuidora del Caribe',
            nit='900.765.432-1',
            categoria='Papelería',
            contacto='Luis Pérez',
            telefono='3004445566',
            email='luis@caribe.test',
            estado='inactivo',
        )

        self.normal = Producto.objects.create(
            nombre='Resma de papel carta',
            categoria='Papelería',
            precio=18500,
            cantidad=50,
            stock_min=10,
            proveedor=self.proveedor,
        )
        self.bajo = Producto.objects.create(
            nombre='Tóner para impresora',
            categoria='Insumos',
            precio=120000,
            cantidad=5,
            stock_min=10,
            proveedor=self.proveedor,
        )
        self.sin_stock = Producto.objects.create(
            nombre='Cable USB-C',
            categoria='Tecnología',
            precio=35000,
            cantidad=0,
            stock_min=10,
            proveedor=self.proveedor,
        )

    def _ids(self, url, **params):
        resp = self.client.get(url, params)
        assert resp.status_code == status.HTTP_200_OK, resp.content
        return {item['id'] for item in resp.json()['results']}

    # ------------------------------------------------------------- productos
    def test_estado_stock_filtra_por_valores_canonicos(self):
        url = reverse('productos:api_productos_list')

        assert self._ids(url, estado_stock='normal') == {self.normal.id}
        assert self._ids(url, estado_stock='bajo') == {self.bajo.id}
        assert self._ids(url, estado_stock='sin_stock') == {self.sin_stock.id}

    def test_estado_stock_invalido_devuelve_400(self):
        resp = self.client.get(
            reverse('productos:api_productos_list'),
            {'estado_stock': 'Stock Bajo'},  # etiqueta humana, no valor canónico
        )

        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        error = resp.json()['errors'][0]
        assert error['field'] == 'estado_stock'
        assert set(error['allowed']) == {'normal', 'bajo', 'sin_stock'}

    def test_busqueda_productos_acepta_search_y_q(self):
        url = reverse('productos:api_productos_list')

        assert self._ids(url, search='Tóner') == {self.bajo.id}
        assert self._ids(url, q='Tóner') == {self.bajo.id}

    def test_estado_producto_filtra_y_valida(self):
        url = reverse('productos:api_productos_list')

        assert len(self._ids(url, estado='activo')) == 3
        resp = self.client.get(url, {'estado': 'vendido'})
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    # ------------------------------------------------------------ proveedores
    def test_busqueda_proveedores_acepta_search_y_q(self):
        url = reverse('productos:api_proveedores_list')

        assert self._ids(url, search='Andina') == {self.proveedor.id}
        assert self._ids(url, q='Andina') == {self.proveedor.id}

    def test_estado_proveedor_filtra(self):
        url = reverse('productos:api_proveedores_list')

        assert self._ids(url, estado='inactivo') == {self.proveedor_inactivo.id}

    # ----------------------------------------------------------------- ventas
    def test_estado_venta_filtra_y_valida(self):
        completada = Venta.objects.create(
            cliente='Cliente A', numero_factura='FAC-TEST-1',
            estado='completada', total=1000,
        )
        cancelada = Venta.objects.create(
            cliente='Cliente B', numero_factura='FAC-TEST-2',
            estado='cancelada', total=2000,
        )
        url = reverse('productos:api_ventas_list')

        assert self._ids(url, estado='completada') == {completada.id}
        assert self._ids(url, estado='cancelada') == {cancelada.id}

        resp = self.client.get(url, {'estado': 'pagada'})
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
