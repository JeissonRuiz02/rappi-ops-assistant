import unittest

from src.data.loader import cargar_datos_excel
from src.engine.router import try_route


class TestRouterRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datasets = cargar_datos_excel("data/rappi_ops_metrics.xlsx")

    def assert_routed(self, question: str):
        payload = try_route(question, self.datasets)
        self.assertIsNotNone(payload, msg=f"Question did not route: {question}")
        self.assertIn("output", payload)
        self.assertIn("intent", payload)
        self.assertIn("result_data", payload)
        self.assertIn("### Resumen ejecutivo", payload["output"])
        self.assertIn("### Resultado", payload["output"])
        self.assertIn("### Siguiente paso operacional", payload["output"])
        return payload

    def test_top_lead_penetration_spanish(self):
        payload = self.assert_routed("¿Cuáles son las 5 zonas con mayor Lead Penetration esta semana?")
        self.assertEqual(payload["intent"], "top_lead_penetration")
        self.assertIsNotNone(payload["chart"])
        self.assertEqual(payload["chart"]["type"], "bar")

    def test_top_lead_penetration_variant(self):
        payload = self.assert_routed("Dame el ranking top de zonas con lead penetration")
        self.assertEqual(payload["intent"], "top_lead_penetration")

    def test_perfect_orders_comparison(self):
        payload = self.assert_routed("Compara Perfect Order entre zonas Wealthy y Non Wealthy en México")
        self.assertEqual(payload["intent"], "perfect_orders_by_zone_type")
        self.assertEqual(payload["chart"]["type"], "bar")

    def test_avg_by_country(self):
        payload = self.assert_routed("¿Cuál es el promedio de Lead Penetration por país?")
        self.assertEqual(payload["intent"], "avg_lead_by_country")

    def test_multivariable(self):
        payload = self.assert_routed("¿Qué zonas tienen alto Lead Penetration pero bajo Perfect Order?")
        self.assertEqual(payload["intent"], "high_lead_low_perfect")
        self.assertEqual(payload["chart"]["type"], "scatter")

    def test_trend_evolution(self):
        payload = self.assert_routed("Muestra la evolución de Gross Profit UE en Chapinero últimas 8 semanas")
        self.assertEqual(payload["intent"], "trend_8w")
        self.assertEqual(payload["chart"]["type"], "line")

    def test_trend_variant_keyword(self):
        payload = self.assert_routed("Necesito la tendencia de gross profit en Chapinero l8w a l0w")
        self.assertEqual(payload["intent"], "trend_8w")

    def test_orders_growth(self):
        payload = self.assert_routed(
            "¿Cuáles son las zonas que más crecen en órdenes en las últimas 5 semanas y qué podría explicar el crecimiento?"
        )
        self.assertEqual(payload["intent"], "orders_growth_5w")
        self.assertEqual(payload["chart"]["type"], "bar")
        self.assertIn("Perfect Orders", payload["output"])
        self.assertIn("Gross Profit UE", payload["output"])

    def test_orders_growth_variant(self):
        payload = self.assert_routed("Top growth de orders en 5 semanas")
        self.assertEqual(payload["intent"], "orders_growth_5w")

    def test_unhandled_open_question_returns_none(self):
        payload = try_route("¿Cómo debería organizar mi equipo este trimestre?", self.datasets)
        self.assertIsNone(payload)

    def test_contextual_country_follow_up(self):
        context = {"country": "MX"}
        payload = try_route(
            "Compara Perfect Order entre zonas Wealthy y Non Wealthy",
            self.datasets,
            context_state=context,
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload["intent"], "perfect_orders_by_zone_type")
        self.assertIn("MX", payload["output"])

    def test_contextual_trend_follow_up(self):
        context = {"zone": "Chapinero", "metric": "Gross Profit UE"}
        payload = try_route(
            "Muéstrame la tendencia de las últimas 8 semanas",
            self.datasets,
            context_state=context,
        )
        self.assertIsNotNone(payload)
        self.assertEqual(payload["intent"], "trend_8w")
        self.assertEqual(payload["chart"]["type"], "line")


if __name__ == "__main__":
    unittest.main()
