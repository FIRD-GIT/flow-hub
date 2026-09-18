"""Numeric verification of the US30 cost accounting.

Reproduces a zero-favourable-move round trip to expose double counting
between `adverse_exit_fill` and the explicit spread/slippage charges in
`_close_position`.
"""
import inspect

from app.services.cost_model import get_cost_model


def main():
    cm = get_cost_model("US30")
    p = cm.profile

    print("=== round_trip_points_cost source ===")
    print(inspect.getsource(cm.round_trip_points_cost))

    entry = 40000.0
    raw_exit = 40000.0
    size = 1.0
    pv = p.point_value

    shifted = cm.adverse_exit_fill(raw_exit, "long")
    price_shift_pts = raw_exit - shifted

    spread_side = cm.spread_points_per_side()
    slip_side = cm.slippage_points_per_side()
    sc = spread_side * size * pv * 2
    slc = slip_side * size * pv * 2
    com = cm.commission_round_trip(entry, size)

    gross = (shifted - entry) * pv * size
    total = sc + slc + com
    net = gross - total

    print("\n=== ZERO-MOVE LONG ROUND TRIP (size=1, price unchanged) ===")
    print("raw exit                :", raw_exit)
    print("adverse_exit_fill       :", shifted, "shifted by", round(price_shift_pts, 3), "pts")
    print("gross P&L               : $", round(gross, 2))
    print("explicit spread cost    : $", round(sc, 2))
    print("explicit slippage cost  : $", round(slc, 2))
    print("commission              : $", round(com, 2))
    print("TOTAL CHARGED           : $", round(total, 2))
    print("NET P&L                 : $", round(net, 2))

    total_pts = price_shift_pts + spread_side * 2 + slip_side * 2 + com / pv
    print("\n=== EFFECTIVE COST IN INDEX POINTS (round trip) ===")
    print("price shift             :", round(price_shift_pts, 3), "pts")
    print("explicit spread         :", round(spread_side * 2, 3), "pts")
    print("explicit slippage       :", round(slip_side * 2, 3), "pts")
    print("commission              :", round(com / pv, 3), "pts")
    print("TOTAL                   :", round(total_pts, 3), "pts")
    print("\nUS30 approximate price  :", entry, "-> cost as % of price:", round(total_pts / entry * 100, 5), "%")


if __name__ == "__main__":
    main()