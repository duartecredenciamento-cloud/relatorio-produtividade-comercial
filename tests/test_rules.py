import unittest
from datetime import date, timedelta

import pandas as pd

from src.rules import (add_responsible, calculate_pending, classify_indicator_records,
                       is_active, is_inactive, is_card_or_partnership, make_quality, norm_key,
                       canonical_responsible_name)


class RuleTests(unittest.TestCase):
    def test_pending_date_boundary_and_missing(self):
        today = date(2026, 1, 8)
        self.assertEqual(calculate_pending("Sim", today - timedelta(days=7), today, 7, 10), "Dentro do prazo")
        self.assertEqual(calculate_pending("Revisar", today - timedelta(days=8), today, 7, 10), "META PENDENTE — LARANJA")
        self.assertEqual(calculate_pending("Não", today - timedelta(days=10), today, 7, 10), "META PENDENTE — LARANJA")
        self.assertEqual(calculate_pending("Sim", today - timedelta(days=11), today, 7, 10), "META PENDENTE — VERMELHA")
        self.assertEqual(calculate_pending("Sim", None, today, 7, 10), "META PENDENTE — DATA NÃO INFORMADA")

    def test_normalization_and_inactive_statuses(self):
        self.assertEqual(norm_key("Clínica  São Camilo!"), "CLINICASAOCAMILO")
        self.assertFalse(is_active("NÃO SE APLICA"))
        self.assertFalse(is_active("Cliente sem interesse"))
        self.assertFalse(is_active("Aguardando editais"))
        self.assertTrue(is_inactive("Cliente sem interesse"))
        self.assertTrue(is_active("DESCREDENCIADO"))
        self.assertFalse(is_inactive("DESCREDENCIADO"))
        self.assertTrue(is_active("EM NEGOCIAÇÃO"))
        self.assertTrue(is_card_or_partnership("Cartão de desconto"))
        self.assertTrue(is_card_or_partnership("PARCERIA"))
        self.assertFalse(is_card_or_partnership("OPERADORA"))

    def test_official_priority_overrides(self):
        records = pd.DataFrame([
            {"client": "Cliente Exemplo", "priority": "CREDENCIAMENTO"},
            {"client": "Cliente Exemplo", "priority": "META CREDENCIAMENTO"},
            {"client": "Cliente Exemplo", "priority": "REAJUSTE"},
        ])
        roster = pd.DataFrame([
            {"client": "Cliente Exemplo", "responsible": "Responsável Alfa", "priority": "Todas as PRIORIDADES, com exceção CREDENCIAMENTO e META CREDENCIAMENTO"},
            {"client": "TODOS OS CLIENTES", "responsible": "Responsável Beta", "priority": "CREDENCIAMENTO"},
            {"client": "TODOS OS CLIENTES", "responsible": "Responsável Gama", "priority": "META CREDENCIAMENTO"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Responsável Beta", "Responsável Gama", "Responsável Alfa"])


    def test_client_specific_special_priority_mapping_takes_precedence(self):
        records = pd.DataFrame([
            {"client": "Cliente Cred", "priority": "CREDENCIAMENTO"},
            {"client": "Cliente Meta", "priority": "META CREDENCIAMENTO"},
            {"client": "Cliente Cred", "priority": "REAJUSTE"},
        ])
        roster = pd.DataFrame([
            {"client": "Cliente Cred", "responsible": "Felipe", "priority": "CREDENCIAMENTO"},
            {"client": "Cliente Meta", "responsible": "Karine", "priority": "META CREDENCIAMENTO"},
            {"client": "Cliente Cred", "responsible": "Larissa", "priority": "Todas as PRIORIDADES, com exceção CREDENCIAMENTO e META CREDENCIAMENTO"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Felipe Vasconcelos", "Karine Martinez", "Larissa Adriene"])
        self.assertEqual(result.client_match.tolist(), ["Prioridade especial do cadastro", "Prioridade especial do cadastro", "Cadastro oficial"])


    def test_niziane_scope_is_client_specific_except_global_meta_credenciamento(self):
        clients = ["EMS", "MULHER MODERNA", "CLÍNICA SPORT FISIO CENTER"]
        records = pd.DataFrame([
            {"client": client, "priority": priority}
            for client in ["VIVENCY", *clients]
            for priority in ["REAJUSTE", "CREDENCIAMENTO", "CRED. EDITAL", "META CRED. EDITAL", "META CREDENCIAMENTO"]
        ])
        roster = pd.DataFrame([
            {"client": "VIVENCY", "responsible": "Dulcineia", "priority": "Todas as prioridades, com exceção CREDENCIAMENTO e META CREDENCIAMENTO"},
            *[{
                "client": client,
                "responsible": "Niziane",
                "priority": "Todas as PRIORIDADES, com exceção CREDENCIAMENTO, CRED. EDITAL e META CRED. EDITAL",
            } for client in clients],
            {"client": "TODOS OS CLIENTES", "responsible": "Felipe", "priority": "CREDENCIAMENTO"},
            {"client": "TODOS OS CLIENTES", "responsible": "Niziane", "priority": "META CREDENCIAMENTO"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        owner_by_pair = {(row.client, row.priority): row.responsible for row in result.itertuples()}
        self.assertEqual(owner_by_pair[("VIVENCY", "REAJUSTE")], "Dulcineia Pinheiro")
        self.assertEqual(owner_by_pair[("VIVENCY", "META CREDENCIAMENTO")], "Niziane Lage")
        self.assertNotEqual(owner_by_pair[("VIVENCY", "REAJUSTE")], "Niziane Lage")
        for client in clients:
            with self.subTest(client=client):
                self.assertEqual(owner_by_pair[(client, "REAJUSTE")], "Niziane Lage")
                self.assertEqual(owner_by_pair[(client, "CREDENCIAMENTO")], "Felipe Vasconcelos")
                self.assertEqual(owner_by_pair[(client, "META CREDENCIAMENTO")], "Niziane Lage")
                self.assertNotEqual(owner_by_pair[(client, "CRED. EDITAL")], "Niziane Lage")
                self.assertNotEqual(owner_by_pair[(client, "META CRED. EDITAL")], "Niziane Lage")

    def test_uploaded_official_workbook_drives_normal_and_special_priority_mapping(self):
        from pathlib import Path
        from src.data_loader import read_responsibles
        path = Path(__file__).resolve().parents[1] / "dados" / "clientes_credenciamento_responsaveis.xlsx"
        roster, _ = read_responsibles(path)
        self.assertFalse(roster.empty)
        self.assertTrue({"client", "responsible", "priority"}.issubset(roster.columns))
        records = pd.DataFrame([
            {"client": "INSTITUTO VER - VILA MARIANA", "priority": "REAJUSTE"},
            {"client": "INSTITUTO VER - VILA MARIANA", "priority": "CREDENCIAMENTO"},
            {"client": "INSTITUTO VER - VILA MARIANA", "priority": "META CREDENCIAMENTO"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), [
            "Larissa Adriene", "Felipe Vasconcelos", "Niziane Lage"
        ])

    def test_official_responsible_names_expand_unambiguous_short_names(self):
        expected = {
            "Dulcineia": "Dulcineia Pinheiro",
            "Edvânia": "Edvania Gomes",
            "Erick Viana": "Erick Viana",
            "Felipe": "Felipe Vasconcelos",
            "Julia": "Julia Bono",
            "Karine": "Karine Martinez",
            "Larissa": "Larissa Adriene",
            "Maria Eduarda": "Maria Eduarda",
            "Niziane": "Niziane Lage",
            "Silvana": "Silvana Carvalho",
        }
        for source, official in expected.items():
            with self.subTest(source=source):
                self.assertEqual(canonical_responsible_name(source), official)
        self.assertEqual(canonical_responsible_name("Responsável não identificado"), "Responsável não identificado")

    def test_short_and_full_name_variants_do_not_create_duplicate_owner(self):
        records = pd.DataFrame([{"client": "Cliente Exemplo", "priority": "REAJUSTE"}])
        roster = pd.DataFrame([
            {"client": "Cliente Exemplo", "responsible": "Dulcineia", "priority": "Todas as prioridades"},
            {"client": "Cliente Exemplo", "responsible": "Dulcineia Pinheiro", "priority": "Todas as prioridades"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Dulcineia Pinheiro"])
        self.assertEqual(result.client_match.tolist(), ["Cadastro oficial"])

    def test_matrix_quality_errors_keep_available_operator_even_without_records(self):
        files = [{"name": "matriz-teste.xlsm", "operator": "Operadora Teste", "error": "Falha de leitura", "warnings": ["Estrutura incompleta"]}]
        quality = make_quality(pd.DataFrame(), files, date(2026, 1, 8), 7)
        self.assertEqual(len(quality), 2)
        self.assertEqual(quality.operadora.tolist(), ["Operadora Teste", "Operadora Teste"])
        self.assertEqual(quality.tipo.tolist(), ["Falha de leitura; dados anteriores preservados", "Estrutura incompleta"])

    def test_indicators_separate_card_and_operator_categories(self):
        rows = pd.DataFrame([
            {"service": "CREDENCIAMENTO", "status": "EM NEGOCIAÇÃO", "category": "CARTÃO DE DESCONTO"},
            {"service": "CREDENCIAMENTO", "status": "AGUARDANDO CONTRATO", "category": "OPERADORA"},
            {"service": "CREDENCIAMENTO", "status": "IMPLANTAÇÃO", "category": "PARCERIA"},
        ])
        indicators = classify_indicator_records(rows)
        self.assertEqual(len(indicators["EM NEG. CARTÃO E PARCERIA (EM NEGOCIAÇÃO)"]), 1)
        self.assertEqual(len(indicators["PROCESSOS FINALIZANDO OPERADORA (AG. CONTRATO/IMPLANTAÇÃO)"]), 1)
        self.assertEqual(len(indicators["FINALIZANDO AGUARDANDO CONTRATO"]), 1)


if __name__ == "__main__":
    unittest.main()
