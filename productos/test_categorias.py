"""Catálogo de categorías expuesto a los formularios de la SPA.

La prueba protege dos cosas:
1. La API y las choices de los modelos no pueden divergir.
2. El catálogo debe ser comercial, no de autopartes/motos.
"""
import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from productos.models import Producto, Proveedor


CATEGORIAS_AUTOMOTRICES = {
    'Llantas', 'Baterías', 'Aceites', 'Frenos', 'Filtros',
    'Suspensión', 'Motor', 'Transmisión', 'Eléctrico', 'Carrocería',
}


@pytest.mark.django_db
class CategoriasApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('tester', password='pass12345')
        self.client.force_authenticate(user=self.user)

    def test_categorias_coinciden_con_los_modelos(self):
        resp = self.client.get(reverse('productos:api_categorias'))

        assert resp.status_code == 200, resp.status_code
        data = resp.json()['data']
        assert data['productos'] == [
            {'value': value, 'label': label}
            for value, label in Producto.CATEGORIAS
        ]
        assert data['proveedores'] == [
            {'value': value, 'label': label}
            for value, label in Proveedor.CATEGORIAS
        ]

    def test_categorias_no_incluyen_taxonomia_automotriz(self):
        resp = self.client.get(reverse('productos:api_categorias'))
        data = resp.json()['data']
        valores = {
            item['value']
            for grupo in ('productos', 'proveedores')
            for item in data[grupo]
        }

        assert not valores & CATEGORIAS_AUTOMOTRICES, valores & CATEGORIAS_AUTOMOTRICES

    def test_categorias_requiere_autenticacion(self):
        self.client.force_authenticate(user=None)
        resp = self.client.get(reverse('productos:api_categorias'))

        assert resp.status_code in (401, 403), resp.status_code
