"""Randomized simulation tests for the Dehla Pakad engine.

Plays out hundreds of full rounds and full matches using random-but-legal
moves and asserts the invariants from the rules spec:
  - 52 cards always fully captured across both teams by round end
  - tens always sum to 4
  - the two teams' round scores sum to 53 (or 50/0 on a clean sweep)
  - a match always terminates with a strict winner
  - dealer rotates one seat right every round regardless of outcome
  - illegal moves (wrong turn, suit-following violation) are rejected
"""

import random

from game.cards import Card, Suit
from game.round import Round
from game.rules import IllegalMoveError, is_legal_move, legal_moves, trick_winner_index
from game.match import Match


def play_random_round(dealer: int, rng: random.Random) -> Round:
    rnd = Round(dealer=dealer, rng=rng)
    while not rnd.complete:
        seat = rnd.current_turn
        moves = rnd.legal_moves_for(seat)
        card = rng.choice(moves)
        rnd.play_card(seat, card)
    return rnd


def test_trump_reveals_on_first_void_play():
    """Whenever a player can't follow suit and plays off-suit for the first
    time in the round, trump must be set to that card's suit immediately."""
    rng = random.Random(2024)
    for i in range(3000):
        rnd = Round(dealer=i % 4, rng=rng)
        while not rnd.complete:
            seat = rnd.current_turn
            led = rnd.led_suit()
            has_led_suit = led is not None and any(c.suit == led for c in rnd.hands[seat])
            moves = rnd.legal_moves_for(seat)
            card = rng.choice(moves)
            was_void_play = led is not None and not has_led_suit
            trump_before = rnd.trump
            rnd.play_card(seat, card)
            if was_void_play and trump_before is None:
                assert rnd.trump == card.suit, (
                    f"void play at seat {seat} (card={card}, led={led}) "
                    f"should have set trump to {card.suit}, got {rnd.trump}"
                )


def test_round_invariants_many():
    rng = random.Random(12345)
    for i in range(2000):
        rnd = play_random_round(dealer=i % 4, rng=rng)

        total_captured = len(rnd.captured[0]) + len(rnd.captured[1])
        assert total_captured == 52

        assert rnd.tricks_won[0] + rnd.tricks_won[1] == 13

        tens_total = sum(1 for c in rnd.captured[0] if c.is_ten)
        tens_total += sum(1 for c in rnd.captured[1] if c.is_ten)
        assert tens_total == 4

        scoring = rnd.result
        s0, s1 = scoring["scores"][0], scoring["scores"][1]
        if scoring["clean_sweep"] is not None:
            assert {s0, s1} == {50, 0}
            winner = scoring["clean_sweep"]
            assert rnd.tricks_won[winner] == 13
        else:
            assert s0 + s1 == 53

        assert all(len(h) == 0 for h in rnd.hands.values())


def test_match_terminates_with_strict_winner():
    rng = random.Random(999)
    for i in range(300):
        match = Match(target_score=100, starting_dealer=i % 4, rng=rng)
        plays = 0
        safety_cap = 13 * 500  # generous upper bound on total card-plays
        while not match.complete:
            seat = match.current_round.current_turn
            moves = match.legal_moves_for(seat)
            card = rng.choice(moves)
            match.play_card(seat, card)
            plays += 1
            assert plays < safety_cap, "match did not terminate"

        assert match.winner in (0, 1)
        loser = 1 - match.winner
        assert match.scores[match.winner] >= 100
        assert match.scores[match.winner] > match.scores[loser]


def test_dealer_rotates_one_seat_right_every_round_regardless_of_winner():
    rng = random.Random(42)
    # Absurdly high target so the match never ends naturally within the loop.
    match = Match(target_score=10_000_000, starting_dealer=0, rng=rng)
    dealers = [match.dealer]
    for _ in range(6):
        # current_round is swapped out for a fresh (incomplete) round the
        # instant a round finishes, so watch the play result's own
        # round_complete flag rather than polling current_round.complete.
        round_over = False
        while not round_over:
            seat = match.current_round.current_turn
            moves = match.legal_moves_for(seat)
            card = rng.choice(moves)
            result = match.play_card(seat, card)
            round_over = result.get("round_complete", False)
        dealers.append(match.dealer)
    for i in range(1, len(dealers)):
        assert dealers[i] == (dealers[i - 1] + 1) % 4


def test_out_of_turn_play_rejected():
    rng = random.Random(7)
    rnd = Round(dealer=0, rng=rng)
    current = rnd.current_turn
    other = (current + 1) % 4
    try:
        rnd.play_card(other, rnd.hands[current][0])
    except IllegalMoveError:
        pass
    else:
        raise AssertionError("expected IllegalMoveError for out-of-turn play")


def test_follow_suit_legality_rules():
    hand = [Card(5, Suit.HEARTS), Card(9, Suit.HEARTS), Card(2, Suit.SPADES)]
    moves = legal_moves(hand, Suit.HEARTS)
    assert set(moves) == {Card(5, Suit.HEARTS), Card(9, Suit.HEARTS)}
    assert is_legal_move(hand, Suit.HEARTS, Card(2, Suit.SPADES)) is False
    assert is_legal_move(hand, Suit.HEARTS, Card(5, Suit.HEARTS)) is True

    # Void in the led suit -> anything in hand is legal.
    hand2 = [Card(2, Suit.SPADES), Card(3, Suit.CLUBS)]
    assert set(legal_moves(hand2, Suit.HEARTS)) == set(hand2)

    # Leading (no suit led yet) -> anything is legal.
    assert set(legal_moves(hand, None)) == set(hand)


def test_trick_winner_trump_beats_everything():
    plays = [Card(14, Suit.HEARTS), Card(2, Suit.SPADES), Card(5, Suit.HEARTS), Card(9, Suit.HEARTS)]
    assert trick_winner_index(plays, led_suit=Suit.HEARTS, trump=Suit.SPADES) == 1

    plays_no_trump = [Card(14, Suit.HEARTS), Card(2, Suit.CLUBS), Card(5, Suit.HEARTS), Card(9, Suit.HEARTS)]
    assert trick_winner_index(plays_no_trump, led_suit=Suit.HEARTS, trump=Suit.SPADES) == 0

    plays_no_trump_suit = [Card(3, Suit.HEARTS), Card(2, Suit.CLUBS), Card(11, Suit.HEARTS), Card(9, Suit.HEARTS)]
    assert trick_winner_index(plays_no_trump_suit, led_suit=Suit.HEARTS, trump=None) == 2


def test_clean_sweep_scoring_override():
    rnd = Round(dealer=0)
    rnd.tricks_won = {0: 13, 1: 0}
    ten_cards = [Card(10, s) for s in Suit]
    rnd.captured = {0: ten_cards + [Card(2, Suit.CLUBS)] * 9, 1: []}
    scoring = rnd._score()
    assert scoring["scores"] == {0: 50, 1: 0}
    assert scoring["clean_sweep"] == 0
    assert scoring["round_winner"] == 0


def test_round_winner_tiebreak_on_tricks_when_tens_split_evenly():
    rnd = Round(dealer=0)
    rnd.tricks_won = {0: 7, 1: 6}
    rnd.captured = {
        0: [Card(10, Suit.HEARTS), Card(10, Suit.SPADES)] + [Card(2, Suit.CLUBS)] * 5,
        1: [Card(10, Suit.DIAMONDS), Card(10, Suit.CLUBS)] + [Card(3, Suit.CLUBS)] * 4,
    }
    scoring = rnd._score()
    assert scoring["scores"][0] == 7 + 20
    assert scoring["scores"][1] == 6 + 20
    assert scoring["scores"][0] + scoring["scores"][1] == 53
    assert scoring["round_winner"] == 0  # more tricks, tens tied 2-2
