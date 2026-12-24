# Trading quests

The two chains of trades behind the app's `trades` page (recomp-companion spec
4.3, `checklist`). `tools/extract_trades.py` holds the table below and writes
`pack/maps/<release>/trades.json` (game derived, never committed) with the spot
of each trade.

## How a trade works

The NPC's handler checks that the party holds the item (native 5005) and that
the trade's flag is clear, gives the next item (`lib.e` export 20081 with flag
0) and sets the flag (export 118). The flags sit in the range the game already
sends (512 to 2047), so the page needs no game update. They are part of the
block a new Encore run zeroes, so the ticks start over with it. Flags and items
are the same on both releases.

## Quest 1

| Trade | Flag | Map |
|---|---|---|
| Rat Tail to Stick | 701 | `rty04` |
| Stick to Dentures | 702 | `rtd01` |
| Dentures to Green Paint | 704 | `agn04` |
| Green Paint to Long Johns | 703 | `ags02`, `ags04` |
| Long Johns to Goat's Milk | 705 | `svh02` |
| Goat's Milk to Piggy Bank | 706 | `hno02` |
| Piggy Bank to Speed Shoes | 707 | `ftm03`, `ftm06` |
| Speed Shoes to Fruit Basket | 708 | `hno01` |
| Fruit Basket to Winder | 709 | `cnt42` |
| Winder to Empty Vase | 710 | `wbk03` |
| Empty Vase to Power Ring | 711 | `adg02` |
| Power Ring to Cold Medicine | 712 | `rtd44` |
| Cold Medicine to Spell Book | 713 | `rty04` |
| Spell Book to Aria Temple Key | 714 | `bqj15` |

## Quest 2

| Trade | Flag | Map |
|---|---|---|
| Heart Pendant to Pot | 716 | `fmt04` |
| Pot to Goat Stew | 717 | `tnt42` |
| Goat Stew to Coupon | 718 | `svh02` |
| Coupon to Honey | 757 | `hno02` |
| 20 monster photos to Agogo Droppings | 760 | `agg01` |
| Honey and Agogo Droppings to Odd Candy | 762 | `bqj15` |
| Odd Candy to Glass Ball | 721 | `hno02` |
| Glass Ball to Orb | 722 | `ara07` |
| Orb opens the seal to Noise Dunes | 515 | `xlp10` |

Steps between trades: 758 the honey is handed over (`bqj15`), 759 the photo
request is accepted (`agg01`), 761 the droppings are handed over (`bqj15`), 763
the party rested at the hotel (`bqm45`). The Coupon trade and the Odd Candy
trade also want the scenario counter at 6050 or more. The Heart Pendant step
wants flag 988, set by the Former Servant in `bqm03`.
