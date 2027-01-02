import unittest

from ict_smc_quant.neural_ecosystem import (
    ARCHITECTURES, ModelCard, ModelLink, ModelStage, NeuralModelRegistry,
    catalogue_digest, architecture_links, resolve_architecture_key,
)


class NeuralEcosystemTests(unittest.TestCase):
    def test_catalogue_contains_more_than_twenty_architectures(self):
        self.assertGreaterEqual(len(ARCHITECTURES), 115)
        self.assertIn("kan", ARCHITECTURES)
        self.assertIn("mamba", ARCHITECTURES)
        self.assertIn("pinn", ARCHITECTURES)
        self.assertIn("nerf", ARCHITECTURES)
        self.assertTrue({"nbeats", "nhits", "deeplob", "cnn_soft_attention", "dueling_dqn", "timegan"}.issubset(ARCHITECTURES))
        self.assertEqual(len(ARCHITECTURES), len(set(ARCHITECTURES)))
        self.assertEqual(len(ARCHITECTURES), len(set(ARCHITECTURES)))
        self.assertEqual(len(catalogue_digest()), 64)

    def test_all_architectures_are_linked_once_to_a_family(self):
        links = architecture_links()
        self.assertEqual(len(links), len(ARCHITECTURES))
        self.assertEqual(len({link.source_key for link in links}), len(ARCHITECTURES))
        self.assertTrue(all(link.target_key.startswith("family:") for link in links))
        self.assertEqual(resolve_architecture_key("feedforward_neural_network"), "mlp")

    def test_catalogue_spans_required_families(self):
        families = {spec.family for spec in ARCHITECTURES.values()}
        self.assertTrue({"feedforward", "recurrent", "convolutional", "attention",
                         "graph", "language", "generative", "reinforcement_learning",
                         "ensemble"}.issubset(families))

    def test_registry_registers_and_links_models(self):
        registry = NeuralModelRegistry()
        a = ModelCard("mlp-v1", "mlp", "1.0", ModelStage.CONTRACTED, "features-v1")
        b = ModelCard("gru-v1", "gru", "1.0", ModelStage.CONTRACTED, "sequence-v1")
        registry.register(a)
        registry.register(b)
        edge = registry.link("mlp-v1", "gru-v1", "compared_with")
        self.assertIsInstance(edge, ModelLink)
        self.assertEqual(len(registry.links()), 1)
        self.assertEqual(registry.get("mlp-v1"), a)

    def test_duplicate_identity_conflict_is_rejected(self):
        registry = NeuralModelRegistry()
        registry.register(ModelCard("m1", "mlp", "1", ModelStage.CATALOGUED, "v1"))
        with self.assertRaises(ValueError):
            registry.register(ModelCard("m1", "mlp", "2", ModelStage.CATALOGUED, "v1"))

    def test_training_stage_requires_artifact_provenance(self):
        with self.assertRaises(ValueError):
            ModelCard("m1", "mlp", "1", ModelStage.TRAINED, "v1")
        card = ModelCard("m1", "mlp", "1", ModelStage.TRAINED, "v1",
                         training_dataset_digest="dataset-sha",
                         weights_digest="weights-sha")
        self.assertEqual(card.stage, ModelStage.TRAINED)

    def test_links_require_registered_endpoints_and_known_relations(self):
        registry = NeuralModelRegistry()
        registry.register(ModelCard("m1", "mlp", "1", ModelStage.CATALOGUED, "v1"))
        with self.assertRaises(ValueError):
            registry.link("m1", "missing", "compared_with")
        with self.assertRaises(ValueError):
            registry.link("m1", "m1", "compared_with")
        registry.register(ModelCard("m2", "gru", "1", ModelStage.CATALOGUED, "v1"))
        with self.assertRaises(ValueError):
            registry.link("m1", "m2", "can_trade")


if __name__ == "__main__":
    unittest.main()


def test_user_sequence_aliases_reuse_canonical_models():
    assert resolve_architecture_key("long_gru")=="gru"
    assert resolve_architecture_key("qnn")=="quantum_hybrid"


def test_dependency_layers_and_cycles_without_treating_comparison_as_dependency():
    reg=NeuralModelRegistry()
    for key,arch in (("a","logistic_regression"),("b","random_forest_classifier"),("c","stacked_ensemble"),("d","mlp")):
        reg.register(ModelCard(key,arch,"1",ModelStage.CATALOGUED,"v1"))
    reg.link("a","c","ensemble_member")
    reg.link("b","c","feeds_features_to")
    reg.link("c","a","compared_with")
    assert reg.dependency_plan("c")==(("a","b"),("c",))
    assert reg.dependency_plan()==(("a","b","d"),("c",))
    with __import__("pytest").raises(ValueError,match="cycle"):
        reg.link("c","a","teacher_for")
    assert len(reg.links())==3
