from django.test import SimpleTestCase

from ..admin import HuespedAdminForm
from ..models import Huesped
from ..paises import PAISES


class HuespedAdminFormTests(SimpleTestCase):
    def test_nacionalidad_usa_lista_de_paises(self):
        form = HuespedAdminForm()

        self.assertEqual(
            list(form.fields["nacionalidad"].choices),
            [("", "Elija un país"), *((pais, pais) for pais in PAISES)],
        )

    def test_nacionalidad_rechaza_valores_que_no_estan_en_la_lista(self):
        form = HuespedAdminForm(data={"nacionalidad": "Narnia"})

        self.assertFalse(form.is_valid())
        self.assertIn("nacionalidad", form.errors)

    def test_edicion_conserva_nacionalidad_historica(self):
        huesped = Huesped(nacionalidad="Chilena")
        form = HuespedAdminForm(instance=huesped)

        self.assertIn(("Chilena", "Chilena (actual)"), form.fields["nacionalidad"].choices)
