"""A no in Spanish, French, German or Portuguese closes the company, and an answer in those languages doesn't."""
import pytest

from dealflow.replies import sort_reply

NOES = """No gracias, no nos interesa.|No estamos interesados.|Por favor no nos contacte más.|Quítenos de su lista.|Elimíneme de su lista de correo.|Ya no me escriba.
No me mande más correos.|No me interesa.|Deje de enviar correos.|Por favor, remuévame de la lista.|No contactar de nuevo.|Borre mi correo.|Cancelar suscripción|Darme de baja|Baja por favor
Favor de no enviar más correos|Por favor no me manden mas correos|Sáquenos de su lista|Non merci.|Ne nous contactez plus.|Veuillez me retirer de votre liste.|Désabonner|Se désinscrire|Pas intéressé.
Nein danke.|Kein Interesse.|Bitte keine weiteren E-Mails.|Abmelden|Bitte kontaktieren Sie uns nicht mehr.|Não, obrigado.|Não temos interesse.|Remova-me da lista.|Não envie mais emails.|No grazie."""

OTHERS = """Sí, nos interesa. ¿Cuánto cobra?|Tenemos tres prensas para vender.|Le escribo para decirle que tenemos máquinas.|Ya no está el gerente, contacte a Luis en la planta.|No, todavía no hemos vendido las máquinas.
Por teléfono no, pero ¿me puede enviar más información?|Oui, nous avons deux presses à vendre.|Ja, wir haben zwei Pressen.|Sim, temos três máquinas.|Can you send the terms? We run a Nein brand press.
Our Baja California plant has two presses for sale.|We have no one to contact here yet, envie is our brand.|Retire me from the board next year, but yes, we have presses."""


@pytest.mark.parametrize("words", NOES.replace("\n", "|").split("|"))
def test_a_foreign_no(words):
    assert sort_reply("Ann <ann@acme.example>", "Re: hello", words) == "no"


@pytest.mark.parametrize("words", OTHERS.replace("\n", "|").split("|"))
def test_other_answers_reach_a_person(words):
    assert sort_reply("Ann <ann@acme.example>", "Re: hello", words) == "person"


def test_english_answers_are_not_taken_for_spanish():
    for text in ("We have quite a few in MI. Call it ten presses.", "There is quite a lot at the Flint, MI plant.", "Wir verkaufen einige Maschinen von der Liste."):
        assert sort_reply("ann@acme.example", "Re: hello", text) == "person"
