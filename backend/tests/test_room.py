"""Tests for the Room/RoomRegistry lobby layer: seating, host transfer,
reconnection tokens, kick permissions, and a full room-level match played
through Room.play_card (as the WS layer would drive it).
"""

import random

import pytest

from game.room import Room, RoomError, RoomRegistry


def test_room_registry_creates_unique_codes():
    registry = RoomRegistry()
    room1 = registry.create_room("Table One")
    room2 = registry.create_room("Table Two")
    assert room1.code != room2.code
    assert len(room1.code) == 5
    assert registry.get(room1.code) is room1
    assert registry.get(room1.code.lower()) is room1  # case-insensitive lookup


def test_first_joiner_is_host_and_seats_fill_in_order():
    room = Room(code="ABCDE", name="Test")
    p1 = room.add_player("Alice")
    p2 = room.add_player("Bob")
    assert p1.is_host is True
    assert p2.is_host is False
    assert p1.seat == 0
    assert p2.seat == 1


def test_room_full_after_four_players():
    room = Room(code="ABCDE", name="Test")
    for name in ["A", "B", "C", "D"]:
        room.add_player(name)
    with pytest.raises(RoomError):
        room.add_player("E")


def test_host_transfers_on_disconnect():
    room = Room(code="ABCDE", name="Test")
    p1 = room.add_player("Alice")
    p2 = room.add_player("Bob")
    assert p1.is_host
    room.mark_disconnected(p1.player_id)
    assert room.players[p1.player_id].connected is False
    assert room.players[p2.player_id].is_host is True


def test_rejoin_requires_matching_token():
    room = Room(code="ABCDE", name="Test")
    p1 = room.add_player("Alice")
    room.mark_disconnected(p1.player_id)
    with pytest.raises(RoomError):
        room.rejoin(p1.player_id, "wrong-token")
    rejoined = room.rejoin(p1.player_id, p1.token)
    assert rejoined.connected is True


def test_disconnect_mid_game_keeps_seat_for_rejoin():
    room = Room(code="ABCDE", name="Test")
    players = [room.add_player(n) for n in ["A", "B", "C", "D"]]
    room.start_game(players[0].player_id)
    room.mark_disconnected(players[2].player_id)
    assert room.players[players[2].player_id].seat == 2  # seat retained
    room.rejoin(players[2].player_id, players[2].token)
    assert room.players[players[2].player_id].connected is True


def test_leave_in_lobby_frees_seat_but_leave_midgame_keeps_it():
    room = Room(code="ABCDE", name="Test")
    players = [room.add_player(n) for n in ["A", "B", "C", "D"]]
    room.leave(players[3].player_id)
    assert players[3].player_id not in room.players
    assert 3 in room.open_seats()

    room2 = Room(code="FGHIJ", name="Test2")
    players2 = [room2.add_player(n) for n in ["A", "B", "C", "D"]]
    room2.start_game(players2[0].player_id)
    room2.leave(players2[1].player_id)
    assert players2[1].player_id in room2.players  # still present, just disconnected
    assert room2.players[players2[1].player_id].connected is False


def test_only_host_can_start_and_needs_four_seated():
    room = Room(code="ABCDE", name="Test")
    p1 = room.add_player("Alice")
    p2 = room.add_player("Bob")
    with pytest.raises(RoomError):
        room.start_game(p1.player_id)  # only 2 seated
    p3 = room.add_player("Carol")
    p4 = room.add_player("Dan")
    with pytest.raises(RoomError):
        room.start_game(p2.player_id)  # not host
    room.start_game(p1.player_id, target_score=50)
    assert room.status == "playing"
    assert room.target_score == 50


def test_only_host_can_kick_and_not_self():
    room = Room(code="ABCDE", name="Test")
    p1 = room.add_player("Alice")
    p2 = room.add_player("Bob")
    with pytest.raises(RoomError):
        room.kick(p2.player_id, p1.player_id)  # p2 not host
    with pytest.raises(RoomError):
        room.kick(p1.player_id, p1.player_id)  # can't kick self
    room.kick(p1.player_id, p2.player_id)
    assert p2.player_id not in room.players


def test_play_card_rejects_unseated_and_out_of_turn_and_bad_code():
    room = Room(code="ABCDE", name="Test")
    players = [room.add_player(n) for n in ["A", "B", "C", "D"]]
    room.start_game(players[0].player_id)

    with pytest.raises(RoomError):
        room.play_card("not-a-real-player-id", "AS")

    current_seat = room.match.current_round.current_turn
    wrong_player = next(p for p in players if p.seat != current_seat)
    with pytest.raises(RoomError):
        room.play_card(wrong_player.player_id, "AS")

    correct_player = next(p for p in players if p.seat == current_seat)
    with pytest.raises(RoomError):
        room.play_card(correct_player.player_id, "??X")  # malformed code


def test_full_room_level_match_via_play_card():
    rng = random.Random(2024)
    room = Room(code="ABCDE", name="Test")
    players = [room.add_player(n) for n in ["A", "B", "C", "D"]]
    room.start_game(players[0].player_id, target_score=60)

    by_seat = {p.seat: p for p in players}
    plays = 0
    safety_cap = 13 * 4 * 200
    while room.status == "playing":
        seat = room.match.current_round.current_turn
        moves = room.match.legal_moves_for(seat)
        card = rng.choice(moves)
        room.play_card(by_seat[seat].player_id, card.code())
        plays += 1
        assert plays < safety_cap

    assert room.status == "finished"
    assert room.match.winner in (0, 1)
    assert room.match.scores[room.match.winner] >= 60

    # public_state never leaks other players' hands
    viewer = players[0]
    state = room.public_state(viewer.player_id)
    assert state["your_seat"] == viewer.seat
    hands = state["match"]["round"]["hands"] if state["match"]["round"] else {}
    for seat_str, hand in hands.items():
        if int(seat_str) != viewer.seat:
            assert isinstance(hand, int)  # count only, not actual cards
