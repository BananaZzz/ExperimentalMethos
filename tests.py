from otree.api import Bot, SubmissionMustFail, cu, expect
from . import (
    C, SCENARIOS, Instructions, Decision, Results, Questionnaire, FinalResults,
    calculate_outcome, cumulative_points, custom_export, get_plan_texts,
)


def check_assignment(player, subsession):
    all_rounds = player.in_rounds(1, C.NUM_ROUNDS)
    expect({r.frame for r in all_rounds}, {player.frame})
    expect({r.scenario_id for r in all_rounds}, {s['id'] for s in SCENARIOS})
    frames = [r.frame for r in subsession.get_players()]
    assert abs(frames.count('gain') - frames.count('loss')) <= 1
    if player.round_number == 1:
        rows = list(custom_export(all_rounds))[1:]
        assert all(row[6] is None and row[12] is None for row in rows)


def check_outcome(player, choice, html):
    expect(player.outcome_calculated, True)
    expect(player.risky_choice, int(choice == 'B'))
    expect(player.projects_continued + player.projects_discontinued, C.TOTAL_PROJECTS)
    if choice == 'A':
        expect(player.lottery_draw, 0)
        expect(player.payoff, cu(20))
        expect(player.projects_continued, 2)
    else:
        assert player.lottery_draw in [1, 2, 3]
        expect(player.payoff, cu(60 if player.lottery_draw == 1 else 0))
    saved = (player.lottery_draw, player.projects_continued, player.payoff)
    calculate_outcome(player)
    expect((player.lottery_draw, player.projects_continued, player.payoff), saved)
    assert ('Projects continued' if player.frame == 'gain' else 'Projects discontinued') in html
    assert ('Projects discontinued' if player.frame == 'gain' else 'Projects continued') not in html


def check_final(player, case, html):
    all_rounds = player.in_all_rounds()
    expect(cumulative_points(player), sum((r.payoff for r in all_rounds), cu(0)))
    if case == 'all_safe':
        expect(cumulative_points(player), cu(120))
    for s in SCENARIOS:
        assert s['title'] in html
    rows = list(custom_export(all_rounds))
    expect(len(rows), C.NUM_ROUNDS + 1)
    assert all(len(row) == len(rows[0]) for row in rows)
    expect([row[3] for row in rows[1:]], list(range(1, C.NUM_ROUNDS + 1)))
    assert all(row[8] for row in rows[1:])
    if case != 'all_safe':
        assert all(row[13] == 24 and row[17] == 2.5 for row in rows[1:])


class PlayerBot(Bot):
    cases = ['alternating', 'all_safe', 'all_risky']

    def play_round(self):
        # Keep database objects inside helper functions, not across HTTP submissions.
        check_assignment(self.player, self.subsession)
        if self.round_number == 1:
            yield Instructions
            yield SubmissionMustFail(Decision, {})
            yield SubmissionMustFail(Decision, dict(choice='C'))

        texts = get_plan_texts(self.player)
        assert texts['plan_a_text'] in self.html
        assert texts['plan_b_text'] in self.html
        if self.player.frame == 'gain':
            assert 'will be discontinued' not in self.html
        else:
            assert 'will be continued' not in self.html

        if self.case == 'all_safe':
            choice = 'A'
        elif self.case == 'all_risky':
            choice = 'B'
        else:
            choice = 'A' if (self.round_number + self.player.id_in_group) % 2 == 0 else 'B'
        yield Decision, dict(choice=choice)
        check_outcome(self.player, choice, self.html)
        yield Results

        if self.round_number == C.NUM_ROUNDS:
            yield SubmissionMustFail(Questionnaire, dict(age=-1))
            if self.case == 'all_safe':
                yield Questionnaire, {}
            else:
                yield Questionnaire, dict(
                    age=24, gender='Prefer not to say', study_program='Business',
                    work_experience=2.5,
                )
            check_final(self.player, self.case, self.html)
            yield FinalResults
