"""Milk inventory rules (milk_store.py): which carton a drink is taken from, a drink spilling over to the next carton, the manual
'Out of milk', undo, deleting, presets, consumption sums and the cost (with and without a price, two currencies)."""
import testmode  # noqa: F401  (first: no connection off this computer)
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

import milk_store as ms  # noqa: E402

UTC = timezone.utc


def raises(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except (ValueError, ms.NotFound):
        return True
    return False


def carton(data, name='Mizo', volume=1000, price=None, currency='', expires=''):
    return ms.save_carton(data, {'name': name, 'volume_ml': volume, 'price': price, 'currency': currency, 'expires_on': expires})


def left(data, cid):
    return next(c for c in ms.overview(data, today=date(2026, 10, 27), tz=UTC)['cartons'] if c['id'] == cid)['left_ml']


with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    # validation
    for bad in ({}, {'name': ''}, {'name': 'x', 'volume_ml': 10}, {'name': 'x', 'volume_ml': 'a'}, {'name': 'x', 'volume_ml': 1000, 'price': -1},
                {'name': 'x', 'volume_ml': 1000, 'expires_on': '2026-13-01'}, {'name': 'x', 'volume_ml': 1000, 'expires_on': 'soon'}):
        assert raises(ms.save_carton, data, bad), bad
    assert ms.overview(data, today=date(2026, 10, 27), tz=UTC)['presets'] == ms.DEFAULT_PRESETS  # cortado 50, cappuccino 85

    # no milk at all: the drink is still counted, against no carton
    r = ms.consume(data, 'cappuccino')
    assert len(r['rows']) == 1 and r['rows'][0]['carton_id'] is None and r['rows'][0]['ml'] == 85, r
    ms.undo_drink(data, r['drink_id'])
    assert ms.load_log(data) == []

    # the sealed carton that expires first is opened first
    late = carton(data, 'Late', 1000, expires='2099-11-30')
    soon = carton(data, 'Soon', 1000, expires='2099-11-02')
    none = carton(data, 'No date', 1000)
    r = ms.consume(data, 'cappuccino')
    assert r['rows'][0]['carton_id'] == soon['id'] and left(data, soon['id']) == 915, r
    assert ms.load_carton(data, soon['id'])['status'] == 'open' and ms.load_carton(data, late['id'])['status'] == 'sealed'
    # the open carton goes on, though another expires earlier
    ms.consume(data, 'cortado')
    assert left(data, soon['id']) == 865 and left(data, late['id']) == 1000

    # a drink larger than what is left takes the rest, then the next carton (two rows, one drink)
    ms.consume(data, 'other', 800)
    assert left(data, soon['id']) == 65
    r = ms.consume(data, 'cappuccino')   # 85 = 65 + 20
    assert [(x['carton_id'] == soon['id'], x['ml']) for x in r['rows']] == [(True, 65.0), (False, 20.0)], r['rows']
    assert ms.load_carton(data, soon['id'])['status'] == 'empty' and ms.load_carton(data, soon['id'])['emptied_by'] == 'used'
    assert left(data, late['id']) == 980
    # undo gives the milk back and opens the emptied carton again
    ms.undo_drink(data, r['drink_id'])
    assert left(data, soon['id']) == 65 and ms.load_carton(data, soon['id'])['status'] == 'open' and left(data, late['id']) == 1000

    # the manual 'Out of milk': the rest is not consumption, and an undo does not open it again
    ms.empty_carton(data, soon['id'])
    assert left(data, soon['id']) == 0 and ms.load_carton(data, soon['id'])['emptied_by'] == 'manual'
    r = ms.consume(data, 'cortado')
    assert r['rows'][0]['carton_id'] == late['id'], r
    ms.undo_drink(data, r['drink_id'])
    assert ms.load_carton(data, soon['id'])['status'] == 'empty'
    assert raises(ms.open_carton, data, soon['id'])

    # editing: the volume cannot go below what was taken
    assert raises(ms.save_carton, data, {'id': soon['id'], 'name': 'Soon', 'volume_ml': 500})
    assert ms.save_carton(data, {'id': late['id'], 'name': 'Late 2', 'volume_ml': 1500, 'price': '480'})['price'] == 480

    # deleting a carton removes its drinks too
    ms.delete_carton(data, soon['id'])
    assert all(r_['carton_id'] != soon['id'] for r_ in ms.load_log(data))
    assert raises(ms.delete_carton, data, soon['id'])

    # presets
    ps = ms.save_presets(data, [{'name': 'Cortado', 'ml': 50}, {'name': 'Cappuccino', 'ml': '90'}, {'name': 'Other', 'ml': 100}])
    assert [p['id'] for p in ps] == ['cortado', 'cappuccino', 'other-drink'] and ps[1]['ml'] == 90
    for bad in ([], [{'name': '', 'ml': 50}], [{'name': 'x', 'ml': 2}], [{'name': 'x', 'ml': 'a'}], [{'name': 'x', 'ml': 50}] * 9, 'no'):
        assert raises(ms.save_presets, data, bad), bad
    assert raises(ms.consume, data, 'latte') and raises(ms.consume, data, 'other', 0) and raises(ms.consume, data, 'other', 'x')

    # a broken carton file is named, not fatal
    (data / 'milk' / 'milk-bad.json').write_text('not json', encoding='utf-8')
    assert ms.overview(data, today=date(2026, 10, 27), tz=UTC)['broken'] == ['milk-bad.json']

with tempfile.TemporaryDirectory() as tmp:
    # consumption and cost: days and weeks around midnight, a carton with and without a price, two currencies
    data = Path(tmp)
    huf = carton(data, 'Priced', 1000, price=500, currency='HUF')
    eur = carton(data, 'Euro', 1000, price=2, currency='EUR')
    free = carton(data, 'No price', 1000)
    ms.open_carton(data, huf['id'])

    def at(day, hour, minute=0):
        return datetime(2026, 10, day, hour, minute, tzinfo=UTC)

    ms.consume(data, 'cappuccino', now=at(27, 8))          # today (a Tuesday): 85 ml of the priced carton = 42.5 HUF
    ms.consume(data, 'cortado', now=at(26, 23, 59))        # yesterday, a minute before midnight (Monday)
    ms.consume(data, 'cortado', now=at(27, 0, 1))          # today, a minute after
    ms.consume(data, 'other', 200, now=at(19, 9))          # last week (Monday 19th)
    ms.empty_carton(data, huf['id'])
    ms.open_carton(data, eur['id'])
    ms.consume(data, 'cappuccino', now=at(27, 9))          # 85 ml of the euro carton = 0.17 EUR
    ms.empty_carton(data, eur['id'])
    ms.consume(data, 'cappuccino', now=at(27, 10))         # from the carton without a price
    s = ms.overview(data, today=date(2026, 10, 27), tz=UTC)['summary']
    day = {d['day']: d['ml'] for d in s['days']}
    assert day['2026-10-27'] == 85 + 50 + 85 + 85 and day['2026-10-26'] == 50 and day['2026-10-19'] == 200, day
    assert len(s['days']) == 14
    last, this = s['weeks']                                                  # only the weeks with milk, the oldest first
    assert (last['week'], last['ml'], last['count'], last['drinks']) == ('2026-10-19', 200, 1, {'Other': {'count': 1, 'ml': 200}}), last
    assert (this['week'], this['ml'], this['count']) == ('2026-10-26', 355, 5), this     # Monday 26th starts this week
    assert this['drinks'] == {'Cappuccino': {'count': 3, 'ml': 255}, 'Cortado': {'count': 2, 'ml': 100}}, this
    assert s['drink_count'] == 6 and {d['name']: d['count'] for d in s['drinks']} == {'Cappuccino': 3, 'Cortado': 2, 'Other': 1}
    assert last['cost'] == {'HUF': {'amount': 100, 'drinks': 1}} and last['unpriced'] == 0, last          # 200 ml of a 500 HUF litre
    assert this['cost'] == {'HUF': {'amount': 92.5, 'drinks': 3}, 'EUR': {'amount': 0.17, 'drinks': 1}}, this   # two currencies apart
    assert this['unpriced'] == 1, this                                       # the drink from the carton without a price
    later = ms.overview(data, today=date(2027, 10, 27), tz=UTC)['summary']   # a year later the old weeks are still there
    assert [w['week'] for w in later['weeks']] == ['2026-10-19', '2026-10-26'] and not any(d['ml'] for d in later['days']), later

# several cartons at once, and the stock by milk type: how many are full (sealed) and how many started
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    made = ms.save_carton(data, {'name': 'Mizo 2.8 %', 'volume_ml': 1000, 'price': 450, 'currency': 'HUF', 'count': 4})
    assert made['created'] == 4 and len(made['cartons']) == 4 and len({c['id'] for c in made['cartons']}) == 4, made
    ms.save_carton(data, {'name': 'Oat', 'volume_ml': 1000})
    for bad in (0, 25, 'x'):
        assert raises(ms.save_carton, data, {'name': 'x', 'volume_ml': 1000, 'count': bad}), bad
    assert raises(ms.save_carton, data, {'id': made['cartons'][0]['id'], 'name': 'x', 'volume_ml': 1000, 'count': 2})  # a count is for new cartons
    ms.consume(data, 'cappuccino')   # opens one Mizo (expiry equal: the oldest created)
    ms.consume(data, 'cortado')
    types = {x['name']: x for x in ms.overview(data, today=date(2026, 10, 27), tz=UTC)['types']}
    mizo = types['Mizo 2.8 %']
    assert (mizo['full'], mizo['started'], mizo['empty']) == (3, 1, 0), mizo
    assert mizo['left_ml'] == 3865 and mizo['volume_ml'] == 4000 and [c['status'] for c in mizo['cartons']] == ['open', 'sealed', 'sealed', 'sealed'], mizo
    assert (types['Oat']['full'], types['Oat']['started']) == (1, 0)
    ms.empty_carton(data, mizo['cartons'][0]['id'])
    again = {x['name']: x for x in ms.overview(data, today=date(2026, 10, 27), tz=UTC)['types']}['Mizo 2.8 %']
    assert (again['full'], again['started'], again['empty']) == (3, 0, 1), again

# a drink tagged on a shot (Shot viewer): a shot is two servings, so it takes the milk twice (2 x cortado = 100 ml); a changed tag swaps
# the drink, clearing gives the milk back
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    box = carton(data, 'Mizo', 1000)
    assert raises(ms.set_shot_drink, data, '', '2026-10-27T06:22:00Z', 'cortado') and raises(ms.set_shot_drink, data, '259', '', 'latte')
    r = ms.set_shot_drink(data, '259', '2026-10-27T06:22:00Z', 'cortado')
    assert r['drink'] == 'cortado' and left(data, box['id']) == 900, r
    K1 = '259|2026-10-27T06:22:00Z'
    assert ms.shot_drinks(data) == {K1: {'drink': 'cortado', 'name': 'Cortado', 'ml': 100.0, 'servings': 2, 'drink_id': r['drink_id'], 'milk': '', 'used': 'Mizo'}}
    assert set(ms.shot_costs(data)[K1]) == {'cost', 'unpriced'}, ms.shot_costs(data)
    assert ms.load_log(data)[0]['shot_id'] == '259' and ms.load_log(data)[0]['servings'] == 2
    assert ms.overview(data, today=date(2026, 10, 27), tz=UTC)['summary']['drink_count'] == 2   # a shot is two drinks
    again = ms.set_shot_drink(data, '259', '2026-10-27T06:22:00Z', 'cortado')    # the same tag again: nothing is taken twice
    assert again['drink_id'] == r['drink_id'] and left(data, box['id']) == 900
    ms.set_shot_drink(data, '259', '2026-10-27T06:22:00Z', 'cappuccino')           # another drink: the first is given back
    assert left(data, box['id']) == 830 and ms.shot_drinks(data)[K1]['drink'] == 'cappuccino' and ms.shot_drinks(data)[K1]['ml'] == 170.0
    ms.set_shot_drink(data, '260', '2026-10-27T07:00:00Z', 'cortado')
    ms.set_shot_drink(data, '259', '2026-10-27T06:22:00Z', None)                    # cleared
    assert left(data, box['id']) == 900 and list(ms.shot_drinks(data)) == ['260|2026-10-27T07:00:00Z']
    # a wiped machine reuses ids: the same id with another time is another shot, both keep their drink
    ms.set_shot_drink(data, '260', '2026-12-01T07:00:00Z', 'cortado')
    assert left(data, box['id']) == 800 and sorted(ms.shot_drinks(data)) == ['260|2026-10-27T07:00:00Z', '260|2026-12-01T07:00:00Z']
    ms.undo_drink(data, ms.shot_drinks(data)['260|2026-12-01T07:00:00Z']['drink_id'])   # undone on the Milk page: that shot has no drink
    assert list(ms.shot_drinks(data)) == ['260|2026-10-27T07:00:00Z'] and left(data, box['id']) == 900

# a shot tagged with a milk brand (carton name): only that brand's cartons give the milk; what they cannot give is no milk, never another brand
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    mizo, oat = carton(data, 'Mizo', 1000), carton(data, 'Oat', 150)
    T = '2026-10-27T06:22:00Z'
    r = ms.set_shot_drink(data, '300', T, 'cortado', 'Oat')
    assert r['milk'] == 'Oat' and left(data, oat['id']) == 50 and left(data, mizo['id']) == 1000, r
    assert ms.shot_drinks(data)['300|' + T]['milk'] == 'Oat' and ms.shot_drinks(data)['300|' + T]['used'] == 'Oat'
    ms.set_shot_drink(data, '300', T, 'cortado', 'Oat')                      # same drink and brand: nothing taken twice
    assert left(data, oat['id']) == 50
    ms.set_shot_drink(data, '300', T, 'cortado', 'Mizo')                     # another brand: the Oat comes back, Mizo is used
    assert left(data, oat['id']) == 150 and left(data, mizo['id']) == 900
    r = ms.set_shot_drink(data, '301', T, 'cappuccino', 'Oat')               # 170 ml wanted, 150 in the Oat: 20 ml is no milk, Mizo untouched
    rows = [x for x in ms.load_log(data) if x.get('shot_id') == '301']
    assert [(x['carton_id'] == oat['id'], x['ml']) for x in rows] == [(True, 150.0), (False, 20.0)] and rows[1]['carton_id'] is None, rows
    assert left(data, mizo['id']) == 900
    ms.set_shot_drink(data, '301', T, 'cappuccino')                          # automatic again: the open Mizo carton
    assert left(data, mizo['id']) == 730 and left(data, oat['id']) == 150

# a shot's milk typed by hand (Shot viewer -> Edit): the total for the shot replaces the preset's amount (a cortado shot is 100 ml)
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    box = carton(data, 'Box', 1000)
    T = '2026-10-27T06:22:00Z'
    ms.set_shot_drink(data, '400', T, 'cortado')
    assert ms.shot_drinks(data)['400|' + T]['ml'] == 100.0 and left(data, box['id']) == 900
    r = ms.set_shot_drink(data, '400', T, 'cortado', None, 140)             # the same drink, another amount: the first 100 ml comes back
    assert ms.shot_drinks(data)['400|' + T]['ml'] == 140 and left(data, box['id']) == 860 and r['ml'] == 140, r
    ms.set_shot_drink(data, '400', T, 'cortado', None, 140)                 # the same amount again: nothing taken twice
    assert left(data, box['id']) == 860
    ms.set_shot_drink(data, '400', T, 'cortado')                              # no amount given: the typed one stays
    assert ms.shot_drinks(data)['400|' + T]['ml'] == 140 and left(data, box['id']) == 860
    assert raises(ms.set_shot_drink, data, '400', T, 'cortado', None, 0) and raises(ms.set_shot_drink, data, '400', T, 'cortado', None, 'lots')
    assert raises(ms.set_shot_drink, data, '400', T, 'cortado', None, 5000)
    assert ms.shot_drinks(data)['400|' + T]['ml'] == 140                    # a refused amount changes nothing
    assert ms.shot_drinks(data)['400|' + T]['servings'] == 2                  # still counted as two drinks

# a shot that empties the open carton does not open the next one by itself: open_new=None asks (nothing changes), False leaves it sealed
# (the rest is no milk), True opens it
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    first, second = carton(data, 'Mizo', 1000), carton(data, 'Mizo', 1000)
    ms.consume(data, 'other', 900)                                            # the first carton is open with 100 ml left
    assert ms.load_carton(data, first['id'])['status'] == 'open' and ms.load_carton(data, second['id'])['status'] == 'sealed'
    T = '2026-10-27T06:22:00Z'
    log_before = ms.load_log(data)
    try:
        ms.set_shot_drink(data, '500', T, 'cappuccino', None, None, None)    # 170 ml wanted, 100 left: a new carton would have to be opened
        raise AssertionError('should ask')
    except ms.NewCartonNeeded as ask:
        assert ask.info['remaining_ml'] == 70 and ask.info['name'] == 'Mizo', ask.info
    assert ms.load_log(data) == log_before and ms.load_carton(data, second['id'])['status'] == 'sealed'   # asking changed nothing
    ms.set_shot_drink(data, '500', T, 'cappuccino', None, None, False)       # "no": the open one gives its 100, the rest is no milk, the sealed one stays sealed
    rows = [x for x in ms.load_log(data) if x.get('shot_id') == '500']
    assert [(x['carton_id'], x['ml']) for x in rows] == [(first['id'], 100.0), (None, 70.0)], rows
    assert ms.load_carton(data, second['id'])['status'] == 'sealed'
    ms.set_shot_drink(data, '500', T, None)                                   # cleared: the first carton has its 100 ml back and is open again
    assert left(data, first['id']) == 100
    ms.set_shot_drink(data, '500', T, 'cappuccino', None, None, True)         # "yes": the second carton is opened for the rest
    rows = [x for x in ms.load_log(data) if x.get('shot_id') == '500']
    assert [(x['carton_id'], x['ml']) for x in rows] == [(first['id'], 100.0), (second['id'], 70.0)], rows
    assert ms.load_carton(data, second['id'])['status'] == 'open'

# changing a tagged shot's drink asks before it opens a carton, and the earlier drink stays tagged while the question is open
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    first, second = carton(data, 'Mizo', 1000), carton(data, 'Mizo', 1000)
    ms.consume(data, 'other', 900)
    T = '2026-10-27T06:22:00Z'
    ms.set_shot_drink(data, '501', T, 'cortado')                              # 100 ml: empties the first carton
    assert ms.load_carton(data, first['id'])['status'] == 'empty' and ms.load_carton(data, second['id'])['status'] == 'sealed'
    try:
        ms.set_shot_drink(data, '501', T, 'cappuccino', None, None, None)    # 170 ml: the cortado's 100 come back, 70 more need a new carton
        raise AssertionError('should ask')
    except ms.NewCartonNeeded as ask:
        assert ask.info['remaining_ml'] == 70, ask.info
    assert ms.shot_drinks(data)['501|' + T]['drink'] == 'cortado' and ms.load_carton(data, first['id'])['status'] == 'empty'

# the amount left in an open carton, set by hand (it was poured away, or measured): not a drink, so no consumption or cost
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    box = carton(data, 'Mizo', 1000, price=500, currency='HUF')
    assert raises(ms.set_carton_left, data, box['id'], 300)                          # a sealed carton has nothing to measure: it is full
    ms.consume(data, 'other', 200)                                                   # opens it: 800 left
    c = ms.set_carton_left(data, box['id'], 350.5)
    assert c['adjust_ml'] == 449.5 and left(data, box['id']) in (350, 351), c
    assert abs(ms.left_ml(ms.load_carton(data, box['id']), ms.load_log(data)) - 350.5) < 0.01
    ov = ms.overview(data, today=date(2026, 10, 27), tz=UTC)['summary']
    assert ov['drink_count'] == 1, ov                                                # the correction is not a drink
    ms.consume(data, 'other', 50)                                                    # later drinks count from the set amount
    assert abs(ms.left_ml(ms.load_carton(data, box['id']), ms.load_log(data)) - 300.5) < 0.01
    c = ms.set_carton_left(data, box['id'], 1000)                                    # a full carton again (it was only a drink short)
    assert abs(ms.left_ml(c, ms.load_log(data)) - 1000) < 0.01
    for bad in (0, -5, 1001, 'lots', None):
        assert raises(ms.set_carton_left, data, box['id'], bad), bad
    assert raises(ms.set_carton_left, data, 'milk-nope00', 100)
    ms.empty_carton(data, box['id'])
    assert raises(ms.set_carton_left, data, box['id'], 100)                          # an empty one is not an open one

# a drink larger than the only carton's rest: the rest from it, the remainder against no carton (the drink still counts)
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    only = carton(data, 'Only', 100)
    r = ms.consume(data, 'other', 150)
    assert [(x['carton_id'], x['ml']) for x in r['rows']] == [(only['id'], 100.0), (None, 50.0)], r['rows']
    assert ms.load_carton(data, only['id'])['status'] == 'empty'
    assert ms.overview(data, today=date(2026, 10, 27), tz=UTC)['summary']['drink_count'] == 1

# a carton opened by mistake goes back to sealed; and the question names the sealed cartons and opens the chosen one
with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    a, b, c = carton(data, 'Mizo', 1000), carton(data, 'Mizo', 1000), carton(data, 'Mizo', 500)
    ms.open_carton(data, b['id'])
    sealed = ms.seal_carton(data, b['id'])
    assert sealed['status'] == 'sealed' and sealed['opened_at'] == '', sealed
    for bad in (a['id'],):   # a sealed carton cannot be sealed again
        try:
            ms.seal_carton(data, bad)
            raise AssertionError('a sealed carton')
        except ValueError:
            pass
    ms.open_carton(data, a['id']); ms.consume(data, 'other', 1000)   # a is emptied: the next drink needs a sealed one
    try:
        ms.consume(data, 'cortado', open_new=None)
        raise AssertionError('should ask')
    except ms.NewCartonNeeded as ask:
        assert {x['id'] for x in ask.info['cartons']} == {b['id'], c['id']} and ask.info['cartons'][0].keys() >= {'name', 'volume_ml', 'expires_on'}, ask.info
    ms.consume(data, 'cortado', open_new=True, prefer=c['id'])
    assert ms.load_carton(data, c['id'])['status'] == 'open' and ms.load_carton(data, b['id'])['status'] == 'sealed'
    try:   # milk has been taken from c: it stays open
        ms.seal_carton(data, c['id'])
        raise AssertionError('used carton')
    except ValueError:
        pass

with tempfile.TemporaryDirectory() as tmp:   # an expired carton is never opened by itself, and the milk in use goes on with its own brand
    data = Path(tmp)
    day = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
    old = carton(data, 'Coconut', 1000, expires='2026-11-11')
    soon = carton(data, 'Almond', 1000, expires='2027-06-27')
    mine = [carton(data, 'Oat', 100, expires='2027-07-06') for _ in range(2)]
    ms.open_carton(data, mine[0]['id'])
    assert ms.overview(data, today=day.date(), tz=UTC)['next']['id'] == mine[1]['id']
    got = ms.consume(data, 'other', 150, now=day)['rows']
    assert [r['carton_id'] for r in got] == [mine[0]['id'], mine[1]['id']], got
    got = ms.consume(data, 'other', 100, now=day)['rows']      # no Oat left: the one that expires first, not the expired one
    assert [r['carton_id'] for r in got] == [mine[1]['id'], soon['id']], got
    ms.empty_carton(data, soon['id'])
    seen = ms.overview(data, today=day.date(), tz=UTC)
    assert seen['next'] is None and next(c for c in seen['cartons'] if c['id'] == old['id'])['expired'], seen
    got = ms.consume(data, 'other', 50, now=day)['rows']       # only expired milk in the house: no milk, and the carton stays sealed
    assert [r['carton_id'] for r in got] == [None] and ms.load_carton(data, old['id'])['status'] == 'sealed', got
    try:   # a shot asks; the expired one is offered and says so, and is opened when it is chosen
        ms.consume(data, 'other', 50, now=day, open_new=None)
        raise AssertionError('should ask')
    except ms.NewCartonNeeded as ask:
        assert [(c['id'], c['expired']) for c in ask.info['cartons']] == [(old['id'], True)], ask.info
    got = ms.consume(data, 'other', 50, now=day, prefer=old['id'])['rows']
    assert [r['carton_id'] for r in got] == [old['id']], got

import threading  # noqa: E402  (two phones tap at the same moment: nothing is lost)

with tempfile.TemporaryDirectory() as tmp:
    data = Path(tmp)
    ms.save_carton(data, {'name': 'Big', 'volume_ml': 5000})
    workers = [threading.Thread(target=lambda: [ms.consume(data, 'cortado') for _ in range(10)]) for _ in range(4)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    log = ms.load_log(data)
    assert len(log) == 40 and sum(r['ml'] for r in log) == 2000, len(log)
    assert ms.overview(data, today=date(2026, 10, 27), tz=UTC)['cartons'][0]['left_ml'] == 3000

# NaN and infinity are not a price or a volume (they would make the API answer invalid JSON)
for bad in ({'price': float('nan')}, {'price': float('inf')}, {'volume_ml': float('inf')}, {'price': 10 ** 400}):
    try:
        ms.sanitise_carton({'name': 'x', 'volume_ml': 1000, **bad})
        raise AssertionError(f'accepted {bad}')
    except ValueError:
        pass

print('Milk store test passed.')
