"""Fase 10: precificação dos personalizados no Streamlit == Docito Studio == banco (fonte única, sem tabela própria)."""
import json
import unittest
from pathlib import Path

import app
import docito_pers as dp

GOLDEN = json.loads((Path(__file__).parent / "golden_pers.json").read_text(encoding="utf-8"))


def trad(produto, qtd, cento, regra=None):
    return {"tipo": "unitario", "produto": produto, "qtd": qtd, "preco_cento": cento, "conta_como_doce": True, "cobranca": "Cento", "tematico": False,
            "regra_preco": regra or app.REGRAS_PADRAO.get(float(cento)), "desconto": ""}


def pers(tema, qtd, cento, tabela=None):
    return {"tipo": "unitario", "produto": "Ninho Temático", "qtd": qtd, "preco_cento": cento, "conta_como_doce": True, "cobranca": "Cento", "tematico": True,
            "preco_manual": True, "preco_modo": "personalizado", "regra_preco": None, "tabela_pers": list(tabela or dp.TABELA_PADRAO), "detalhes": tema, "desconto": ""}


def total(itens):
    return round(app.calcular_resumo(itens, {"descricao": "", "valor": 0}, [], [], "")["total"], 2)


class Paridade(unittest.TestCase):
    def test_golden_gerado_pelo_studio(self):
        for nome, p, q, esperado in GOLDEN["casos"]:
            self.assertAlmostEqual(round(dp.total_personalizado(p, q, GOLDEN["tabelas"][nome]), 2), esperado, places=2, msg=f"{nome} p={p} q={q}")

    def test_padrao_50_unidades_62_por_cento(self):
        self.assertEqual(round(dp.total_personalizado(180, 50), 2), 111.6)
        self.assertEqual(dp.total_personalizado(180, 0), 0)
        self.assertEqual(dp.total_personalizado(180, 100), 180)

    def test_validacao_da_tabela(self):
        self.assertEqual(dp.validar_tabela(dp.TABELA_PADRAO), [])
        for t in (list(dp.TABELA_PADRAO[:-1]) + [99.0], [1, 2], [-1] + list(dp.TABELA_PADRAO[1:])):
            self.assertTrue(dp.validar_tabela(t))

    def test_preco_minimo(self):
        self.assertTrue(dp.preco_valido(180)); self.assertFalse(dp.preco_valido(179.99)); self.assertFalse(dp.preco_valido("x"))


class MistasEGrupos(unittest.TestCase):
    def test_exemplos_obrigatorios(self):
        self.assertEqual(total([trad("Brigadeiro de Chocolate", 50, 125), pers("A", 50, 180)]), 174.10)
        self.assertEqual(total([trad("Brigadeiro de Chocolate", 100, 125), pers("A", 50, 180)]), 236.60)
        self.assertEqual(total([trad("Brigadeiro de Chocolate", 75, 125), pers("A", 25, 180)]), 171.15)
        self.assertEqual(total([pers("Safari", 50, 180), pers("Fazenda", 50, 180)]), 223.20)

    def test_tradicionais_pela_quantidade_total_elegivel(self):
        self.assertEqual(total([trad("Brigadeiro de Chocolate", 50, 125), trad("Ninho", 50, 125)]), 125.0)
        self.assertEqual(total([trad("Brigadeiro de Chocolate", 50, 125), trad("Beijinho", 50, 130)]), 127.5)

    def test_grupo_do_mesmo_tema_e_sem_tema(self):
        self.assertEqual(total([pers("Safari", 25, 180), pers(" safari ", 25, 180)]), 111.6)
        self.assertEqual(total([pers("", 25, 180), pers("", 25, 180)]), 154.8)
        itens = [trad("Brigadeiro de Chocolate", 40, 125), pers("Safari", 13, 200), pers("safari", 37, 200)]
        self.assertAlmostEqual(sum(s[0] for s in app.calcular_subtotais(itens)), app.calcular_resumo(itens, {"descricao": "", "valor": 0}, [], [], "")["subtotal"], places=2)

    def test_item_faixas_nao_vira_proporcional(self):
        # preco_modo "faixas" (Studio) segue a tabela de faixas, igual ao Studio e ao banco; só item SEM modo é proporcional
        faixas = pers("A", 50, 160); faixas["preco_modo"] = "faixas"; faixas.pop("tabela_pers"); faixas["regra_preco"] = dict(app.REGRAS_PADRAO[160.0]) if 160.0 in app.REGRAS_PADRAO else None
        sem_modo = dict(faixas); sem_modo.pop("preco_modo")
        self.assertEqual(total([sem_modo]), 80.0)
        self.assertNotEqual(total([faixas]), 80.0) if faixas["regra_preco"] else None

    def test_apliques_nao_contam(self):
        aplique = {"tipo": "unitario", "produto": "Aplique", "qtd": 100, "preco_cento": 500, "conta_como_doce": False, "cobranca": "Unidade", "desconto": ""}
        self.assertEqual(app.calcular_total_doces_pedido([trad("Brigadeiro de Chocolate", 50, 125), aplique]), 50)


class Historico(unittest.TestCase):
    def test_itens_antigos_nao_sao_recalculados_pela_regra_nova(self):
        antigo = pers("A", 50, 200); antigo.pop("preco_modo"); antigo.pop("tabela_pers")      # sem modo: proporcional como sempre foi
        self.assertEqual(total([antigo]), 100.0)
        docito = pers("A", 50, 200); docito["preco_modo"] = "docito"; docito.pop("tabela_pers")  # Fórmula Docito anterior (Studio fase 7)
        self.assertEqual(total([docito]), 120.0)   # 200 x (25+50)/125, igual ao Studio/banco

    def test_tabela_vem_do_banco_ou_padrao(self):
        class Falso:
            def __init__(self, data): self.data = data
            def table(self, _): return self
            def select(self, _): return self
            def eq(self, *_): return self
            def limit(self, _): return self
            def execute(self): return type("R", (), {"data": self.data})()
        t = list(dp.TABELA_PADRAO); t[10] = 63.0
        self.assertEqual(dp.tabela_do_banco(Falso([{"valor": {"versao": 3, "tabela": t}}])), (tuple(t), 3))
        self.assertEqual(dp.tabela_do_banco(Falso([])), (dp.TABELA_PADRAO, 0))
        with self.assertRaises(ValueError):
            dp.tabela_do_banco(Falso([{"valor": {"versao": 2, "tabela": [1, 2]}}]))   # inválida: não cai no padrão
        self.assertEqual(dp.tabela_do_banco(Falso([{"valor": {"versao": 2}}])), (dp.TABELA_PADRAO, 2))   # linha sem tabela = padrão, como o banco
        class Quebrado(Falso):
            def execute(self): raise RuntimeError("rede")
        with self.assertRaises(RuntimeError):
            dp.tabela_do_banco(Quebrado([]))                                             # erro de leitura: propaga
        self.assertFalse(dp.preco_valido(100000)); self.assertTrue(dp.preco_valido(99999.99))


if __name__ == "__main__":
    unittest.main()
