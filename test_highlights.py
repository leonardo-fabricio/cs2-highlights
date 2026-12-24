import unittest

from highlights import Kill, Round, avaliar_round, detectar, montar_trechos

TIMES = {**{f"a{i}": 2 for i in range(5)}, **{f"b{i}": 3 for i in range(5)}}


def rnd(kills, vencedor=2, **kw):
    return Round(1, 1000, 9000, vencedor, dict(TIMES), kills, **kw)


class Testes(unittest.TestCase):
    def test_ace(self):
        h = avaliar_round(rnd([Kill(2000 + i * 1000, "a0", f"b{i}") for i in range(5)]), "a0")
        self.assertEqual(h.motivos, ["ACE"])

    def test_teamkill_e_suicidio_nao_contam(self):
        self.assertIsNone(avaliar_round(rnd([Kill(2000, "a0", "a1"), Kill(2100, "a0", "a0")]), "a0"))

    def clutch(self, **kw):
        ks = [Kill(2000 + i, "b0", f"a{i}") for i in range(1, 5)]
        ks += [Kill(3000 + i, "a1", f"b{i}") for i in range(2, 5)]
        return rnd(ks, **kw)

    def test_clutch_vencido(self):
        r = self.clutch()
        r.kills = [k for k in r.kills if k.atacante != "a1"]
        r.kills += [Kill(4000, "a0", "b0")]
        self.assertIn("clutch 1v5", avaliar_round(r, "a0").motivos)

    def test_clutch_perdido(self):
        r = self.clutch(vencedor=3)
        r.kills += [Kill(4000, "a0", "b0")]
        self.assertNotIn("clutch", " ".join(avaliar_round(r, "a0").motivos))

    def test_clutch_so_esperando_nao_conta(self):
        self.assertIsNone(avaliar_round(self.clutch(), "a0"))

    def test_clutch_por_defuse(self):
        self.assertIn("clutch 1v5", avaliar_round(self.clutch(defusou="a0"), "a0").motivos)

    def test_trechos_juntam_e_respeitam_inicio(self):
        self.assertEqual(montar_trechos([1100, 1200, 5000], 1000), [(1000, 1392), (4680, 5192)])

    def test_ordem_e_minimo(self):
        fraco = rnd([Kill(2000, "a0", "b0")])
        forte = rnd([Kill(2000 + i, "a0", f"b{i}") for i in range(3)])
        self.assertEqual(len(detectar([fraco, forte], "a0")), 1)


if __name__ == "__main__":
    unittest.main()
