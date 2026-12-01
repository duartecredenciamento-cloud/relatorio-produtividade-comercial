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
        self.assertEqual(calculate_pending("Sim", today - timedelta(days=8), today, 7, 10), "META PENDENTE — LARANJA")
        self.assertEqual(calculate_pending("Sim", today - timedelta(days=10), today, 7, 10), "META PENDENTE — LARANJA")
        self.assertEqual(calculate_pending("Sim", today - timedelta(days=11), today, 7, 10), "META PENDENTE — VERMELHA")
        self.assertEqual(calculate_pending("Revisar", today - timedelta(days=11), today, 7, 10), "META PENDENTE — VERMELHA")
        self.assertEqual(calculate_pending("Não", today - timedelta(days=11), today, 7, 10), "META PENDENTE — VERMELHA")
        self.assertEqual(calculate_pending("Sim", None, today, 7, 10), "META PENDENTE — DATA NÃO INFORMADA")

    def test_pending_records_are_date_based_and_exclude_completed_and_inactive(self):
        from src.rules import pending_records
        today = date(2026, 1, 20)
        rows = pd.DataFrame([
            {"status":"EM NEGOCIAÇÃO", "marker_status":"Revisar", "last_contact":today-timedelta(days=11)},
            {"status":"EM NEGOCIAÇÃO", "marker_status":"Não", "last_contact":today-timedelta(days=8)},
            {"status":"EM NEGOCIAÇÃO", "marker_status":"Revisar", "last_contact":today-timedelta(days=7)},
            {"status":"EM NEGOCIAÇÃO", "marker_status":"Revisar", "last_contact":None},
            {"status":"CONCLUÍDO", "marker_status":"Revisar", "last_contact":today-timedelta(days=20)},
            {"status":"NÃO SE APLICA", "marker_status":"Revisar", "last_contact":today-timedelta(days=20)},
        ])
        pending = pending_records(rows, 7, today, 10)
        self.assertEqual(len(pending), 3)
        self.assertEqual(pending.pending_class.tolist(), ["META PENDENTE — VERMELHA", "META PENDENTE — LARANJA", "META PENDENTE — DATA NÃO INFORMADA"])

    def test_normalization_and_inactive_statuses(self):
        self.assertEqual(norm_key("Clínica  São Camilo!"), "CLINICASAOCAMILO")
        self.assertFalse(is_active("NÃO SE APLICA"))
        self.assertFalse(is_active("Cliente sem interesse"))
        self.assertFalse(is_active("Aguardando editais"))
        self.assertFalse(is_active("Aguardando edital"))
        self.assertTrue(is_inactive("Aguardando edital"))
        self.assertTrue(is_inactive("Cliente sem interesse"))
        self.assertFalse(is_active("DESCREDENCIADO"))
        self.assertTrue(is_inactive("DESCREDENCIADO"))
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

    def test_responsible_display_uses_only_source_names(self):
        for source in ("Dulcineia", "Edvânia", "Felipe", "Julia", "Karine", "Larissa", "Niziane", "Silvana", "Erick Viana", "Maria Eduarda", "Vitória Campos", "Layza"):
            with self.subTest(source=source):
                self.assertEqual(canonical_responsible_name(source), source)

    def test_unique_official_client_phrase_matches_matrix_branch_without_fuzzy_guessing(self):
        records = pd.DataFrame([
            {"client": "INSTITUTO VER - SJC", "priority": "REAJUSTE"},
            {"client": "CLÍNICA MVS", "priority": "REAJUSTE"},
            {"client": "DR BRUNO NASCIMENTO", "priority": "REAJUSTE"},
        ])
        roster = pd.DataFrame([
            {"client": "INSTITUTO VER", "responsible": "Larissa", "priority": "Todas as PRIORIDADES"},
            {"client": "MVS", "responsible": "Karine", "priority": "Todas as PRIORIDADES"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Larissa", "Karine", "Responsável não identificado"])
        self.assertEqual(result.client_match.tolist(), ["Correspondência por nome oficial único", "Correspondência por nome oficial único", "Nome sem correspondência única"])

    def test_equal_length_official_name_candidates_stay_unassigned(self):
        records = pd.DataFrame([{"client": "ALFA CENTRO BETA", "priority": "REAJUSTE"}])
        roster = pd.DataFrame([
            {"client": "ALFA CENTRO", "responsible": "Ana", "priority": "Todas as PRIORIDADES"},
            {"client": "CENTRO BETA", "responsible": "Bia", "priority": "Todas as PRIORIDADES"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Responsável não identificado"])
        self.assertEqual(result.client_match.tolist(), ["Nome sem correspondência única"])

    def test_unconfirmed_short_and_full_name_variants_remain_unassigned(self):
        records = pd.DataFrame([{"client": "Cliente Exemplo", "priority": "REAJUSTE"}])
        roster = pd.DataFrame([
            {"client": "Cliente Exemplo", "responsible": "Dulcineia", "priority": "Todas as prioridades"},
            {"client": "Cliente Exemplo", "responsible": "Dulcineia Pinheiro", "priority": "Todas as prioridades"},
        ])
        result = add_responsible(records, roster, pd.DataFrame(columns=["apelido_cliente", "cliente_cadastro"]))
        self.assertEqual(result.responsible.tolist(), ["Responsável não identificado"])
        self.assertEqual(result.client_match.tolist(), ["Cadastro sem responsável único"])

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
