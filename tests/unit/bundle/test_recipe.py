from orderwitness.bundle.recipe import replay_recipe
from orderwitness.models import Verdict
from orderwitness.models.handle import PLACEBO
from orderwitness.probe.witness import Recipe
from orderwitness.verifier.manifest import StaleReason
from tests.unit.verdicts import Keys, candidate, statement


def test_recipe_states_every_arm_and_the_schedule_the_trials_ran_in(keys: Keys) -> None:
    s = statement(keys[1])
    recipe = replay_recipe(s)
    assert recipe is not None
    assert s.report is not None
    ran = tuple(t.recipe for t in sorted(s.report.trials, key=lambda t: t.index))
    assert recipe.schedule == ran
    assert (recipe.seed, recipe.trials_per_arm) == (s.report.seed, 3)
    assert [arm.arm for arm in recipe.arms] == [
        Recipe.ALONE,
        Recipe.PAIR,
        Recipe.RESTORE,
        Recipe.SHAM,
        Recipe.TRANSFER,
    ]


def test_each_arm_runs_the_documented_orders_and_interventions(keys: Keys) -> None:
    recipe = replay_recipe(statement(keys[1]))
    assert recipe is not None
    c = candidate()
    p, v = c.polluter, c.incident.victim
    arms = {arm.arm: arm for arm in recipe.arms}
    assert [run.order for run in arms[Recipe.ALONE].runs] == [(v,)]
    assert [run.order for run in arms[Recipe.PAIR].runs] == [(p, v)]
    restore, sham = arms[Recipe.RESTORE].runs[0], arms[Recipe.SHAM].runs[0]
    assert (restore.intervention, restore.handle, restore.at) == ("restore", c.handle, v)
    assert (sham.intervention, sham.handle, sham.at) == ("restore", PLACEBO, v)
    donor, receiver = arms[Recipe.TRANSFER].runs
    assert (donor.order, donor.intervention, donor.at) == ((p,), "capture", p)
    assert (receiver.order, receiver.intervention, receiver.at) == ((v,), "transfer", v)
    assert (recipe.image, recipe.project_tree) == (c.image, c.project_tree)
    assert (recipe.repository, recipe.revision) == (c.incident.repository, c.incident.revision)


def test_a_stale_verdict_has_no_recipe(keys: Keys) -> None:
    stale = statement(
        keys[1],
        verdict=Verdict.STALE,
        stale_reasons=(StaleReason.PROJECT_TREE_CHANGED,),
        project_tree_after=None,
        report=None,
    )
    assert replay_recipe(stale) is None
