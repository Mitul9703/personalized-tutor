# Synthetic source documents for the learning metric.
#
# Why these exist: on a famous topic (gradient descent, photosynthesis) the
# simulated student already knows the answers, so no tutorial can show a
# learning gain. The control score hits the ceiling and the metric is blind.
# To measure teaching honestly we need material the model has never seen, so
# the ONLY way it can answer is if the tutorial taught it.
#
# These are clearly-fictional, self-contained topics with specific, definite
# facts (names, numbers, cause and effect). They are labeled synthetic on
# purpose: they are teaching fixtures, not claims about the real world. Edit
# freely; keep each fact specific and unguessable.

import os

HERE = os.path.dirname(os.path.abspath(__file__))
NOVEL_DIR = os.path.join(HERE, "data", "novel")

VERNALIS_TIDE = """The Vernalis Tide (A Fictional Oceanographic Phenomenon)

Note: this document describes an invented phenomenon for teaching purposes.

The Vernalis Tide is a seasonal upwelling that occurs along the eastern shelf
of the fictional Calder Sea. It happens once a year, in the local month of
Brumaire, and lasts between nine and eleven days. It is driven by the collision
of two water masses: the cold, dense Harran Current flowing south, and the warm,
less dense Melish Drift flowing north. Where they meet, the denser Harran water
sinks beneath the Melish water and pushes a band of deep water up toward the
surface. This rising deep water is what gives the tide its name.

The rising water carries a nutrient called pelagite, which sits on the sea floor
for most of the year. When pelagite reaches sunlight near the surface, it
triggers a rapid bloom of a microorganism called Calder plankton. The bloom
turns the surface water a distinctive pale violet, which is how coastal
observers know the tide has begun.

The bloom matters because Calder plankton is the only food source for the
ribbonfish, the main catch of the Calder coast. Ribbonfish spawn exactly during
the bloom, so the timing of the Vernalis Tide sets the entire fishing calendar.
If the Harran Current is weak in a given year, the upwelling is shallow, less
pelagite reaches the surface, the bloom is small, and the ribbonfish catch fails.
Fishers therefore watch the temperature of the Harran Current as an early warning:
a Harran Current warmer than four degrees Celsius predicts a weak tide.
"""

KESSLER_SORT = """Kessler Partitioning (A Fictional Sorting Method)

Note: this document describes an invented algorithm for teaching purposes.

Kessler partitioning is a method for sorting a list of numbers. It was designed
to be easy to run by hand. It works in rounds, and each round has two steps.

In the first step, called the anchor step, you pick the middle element of the
current list and call it the anchor. You do not move the anchor yet.

In the second step, called the sweep step, you walk through the list from left to
right. Every element smaller than the anchor is copied into a left pile, in the
order you meet it. Every element larger than the anchor is copied into a right
pile. Elements equal to the anchor are placed in a separate equal pile. At the
end of the sweep you rebuild the list as: left pile, then equal pile, then right
pile.

You then repeat the whole process on the left pile and on the right pile
separately. The equal pile is never touched again, because every element in it is
already in its final place. The method stops when every pile has one element or
is empty.

The key property of Kessler partitioning is that the equal pile is finalized
after a single round, so lists with many repeated values sort very fast. Its main
weakness is that each round copies elements into new piles instead of swapping in
place, so it uses extra memory equal to the size of the list. Because of this
copying, Kessler partitioning is taught as a teaching tool rather than used in
production systems.
"""

MARROW_EXCHANGE = """The Marrow Exchange (A Fictional Physiological Process)

Note: this document describes an invented biological process for teaching purposes.

The marrow exchange is how the grathe, an invented burrowing animal, keeps its
body working during the cold season. The grathe has two separate body fluids. The
first is called quill sap, a thin fluid that carries oxygen. The second is called
rust fluid, a thicker fluid that carries a sugar called molen. The two fluids
never mix. They meet only at a single organ in the chest called the exchange knot.

During the warm season the grathe is active and both fluids flow quickly. During
the cold season the grathe slows down, and the exchange knot takes over. Inside
the knot, oxygen passes from the quill sap into the rust fluid, and waste heat
passes the other way, from the rust fluid back into the quill sap. The important
rule is the direction: oxygen always moves into the rust fluid, and heat always
moves into the quill sap. Students often reverse these two, so it is worth
remembering that the rust fluid gains oxygen while the quill sap gains heat.

The exchange knot only runs when the grathe's core temperature falls below twelve
degrees. Above twelve degrees the knot stays shut and the two fluids simply flow
on their own. Below twelve degrees the knot opens, and the colder the animal gets,
the wider it opens. At four degrees the knot is fully open and the exchange runs
at its fastest.

The exchange matters because molen, the sugar in the rust fluid, can only be
burned for energy when it is combined with oxygen. In the warm season the grathe
breathes and oxygen reaches the rust fluid directly through the lungs. In the cold
season the grathe stops breathing for long stretches, so the only way oxygen can
reach the molen is through the exchange knot. If the knot fails to open, the molen
cannot be burned, the grathe produces no heat, and it will not survive the season.

There is a limit. The exchange knot can only move a fixed amount of oxygen per
hour, about one unit per hour regardless of how wide it is open. Opening wider
does not raise this ceiling; it only lets the knot reach the ceiling at a warmer
temperature. Because of this ceiling, a grathe that enters the cold season with
too little stored molen cannot be saved by the knot working harder, and this is
the most common cause of winter death in the species.
"""

GRENIN_CREDIT = """The Grenin Credit System (A Fictional Village Economy)

Note: this document describes an invented economic system for teaching purposes.

Grenin are the credits used in the invented village of Harrow Fen. They are not
coins; they exist only as entries in the village ledger, which is kept by an
official called the tallier. Villagers earn grenin by doing work for the village
and spend them on shared goods like grain from the common store.

A villager earns grenin at a fixed rate: one grenin for each hour of recorded
work. Work must be witnessed by the tallier to count, which is why unwitnessed
work earns nothing even if it was truly done. This witnessing rule is the single
most misunderstood part of the system, and newcomers often assume all work is
paid.

Grenin decay. Any grenin left unspent lose value at a rate of ten percent of the
starting balance each week. The decay is simple, not compounding: a balance of one
hundred grenin loses exactly ten grenin per week, so after one week it is ninety,
after two weeks eighty, and so on, reaching zero in ten weeks. Decay is meant to
push villagers to spend rather than hoard. People often confuse this weekly decay
with the separate transfer fee described below; they are not the same thing.

When one villager gives grenin to another, the ledger charges a transfer fee of
two grenin per transfer, paid by the sender, no matter how large or small the
transfer is. The fee is flat, so sending one grenin actually costs three, while
sending fifty grenin costs fifty-two. This flat fee makes many tiny transfers
wasteful and encourages villagers to batch their gifts into a single larger
transfer.

There is a ceiling on holdings. No villager may hold more than two hundred grenin
at any moment. Any grenin earned above this ceiling are not stored; they are
forfeited to the common store. Because of the ceiling and the weekly decay
together, a villager who stops spending will first lose the overflow above two
hundred, then watch the remaining balance shrink by ten percent of its starting
value every week. The system is therefore designed so that grenin are only useful
when they move.
"""

TOLLAN_ENGINE = """The Tollan Heat Engine (A Fictional Machine)

Note: this document describes an invented machine for teaching purposes.

The Tollan engine is an invented device that turns a temperature difference into
useful work. It sits between a hot reservoir at temperature Th and a cold
reservoir at temperature Tc, both measured on an absolute scale where zero is the
coldest possible temperature. Heat flows from hot to cold through the engine, and
the engine captures part of that flow as work.

The engine's efficiency, written as the Greek letter eta, is the fraction of the
incoming heat that becomes work. For the Tollan engine the efficiency follows a
specific rule:

    eta = 1 - (Tc / Th) ^ 0.5

The exponent is one half, which is what makes the Tollan engine different from an
ideal engine, whose efficiency would be 1 - (Tc / Th) with no exponent. Because
the ratio Tc / Th is always between zero and one, taking its square root makes it
larger, so the Tollan engine is always less efficient than the ideal engine
operating between the same two reservoirs.

A worked example: suppose Th is 400 and Tc is 100. Then Tc / Th is 0.25, and the
square root of 0.25 is 0.5, so eta is 1 - 0.5, which is 0.5. The engine converts
half of the incoming heat into work. If the engine takes in 80 units of heat, it
produces 40 units of work and passes the remaining 40 units to the cold reservoir.

A common mistake is to think that doubling the hot temperature Th doubles the
work. It does not. Efficiency depends on the ratio Tc / Th, not on Th alone.
Starting from Th = 400 and Tc = 100 and doubling Th to 800 changes the ratio to
0.125, whose square root is about 0.354, giving an efficiency of about 0.646. That
is a rise from 0.5 to about 0.646, a little over a quarter more, not double.

The engine has a floor and a ceiling. If Th equals Tc there is no temperature
difference, the ratio is one, its square root is one, and the efficiency is zero:
no work is possible. Efficiency approaches one only as Tc approaches zero, which
cannot be reached, so a real Tollan engine never reaches perfect efficiency.
"""

SALTIRE_PROTOCOL = """The Saltire Signalling Protocol (A Fictional Network Rule Set)

Note: this document describes an invented communication protocol for teaching purposes.

The Saltire protocol is an invented set of rules that lets two devices, called
nodes, send messages to each other over a single shared wire. Only one node may
send at a time, so the protocol's main job is deciding who sends and making sure
nothing is lost.

Every message is broken into fixed pieces called glyphs. Each glyph carries a
sequence number, starting at one and counting up. When a node receives a glyph
correctly, it must reply with an acknowledgement, called an ack, that names the
sequence number it just received. The sender does not send the next glyph until it
has seen the ack for the current one. This is the heart of the protocol: send one,
wait for its ack, then send the next.

If an ack does not arrive within the timeout, which is fixed at 50 milliseconds,
the sender assumes the glyph was lost and sends the very same glyph again, with the
same sequence number. It will retry up to three times. If all three retries time
out, the sender gives up and reports the link as broken. A frequent source of
confusion is the difference between an ack and a nack: an ack means the glyph
arrived intact, while a nack, described next, means it arrived damaged. They are
opposite signals and must not be treated the same.

When a glyph arrives but is damaged, the receiver sends a nack naming that sequence
number. A nack tells the sender to resend immediately, without waiting for the
50 millisecond timeout. This is why a nack makes recovery faster than a plain loss:
loss is only discovered after the timeout expires, while damage is reported at
once.

Collisions happen when both nodes start sending at the same moment. The rule is
that each node, on detecting a collision, stops and waits a random time between one
and 15 milliseconds before trying again. Because the waits are random, the two
nodes almost never pick the same delay twice in a row, so one of them goes first
and the collision clears. The waiting time is deliberately kept shorter than the
50 millisecond timeout so that a collision is resolved before it would ever be
mistaken for a lost glyph.
"""

DOCS = {"vernalis_tide.txt": VERNALIS_TIDE, "kessler_sort.txt": KESSLER_SORT,
        "marrow_exchange.txt": MARROW_EXCHANGE, "grenin_credit.txt": GRENIN_CREDIT,
        "tollan_engine.txt": TOLLAN_ENGINE, "saltire_protocol.txt": SALTIRE_PROTOCOL}


def write_novel():
    os.makedirs(NOVEL_DIR, exist_ok=True)
    for name, text in DOCS.items():
        with open(os.path.join(NOVEL_DIR, name), "w", encoding="utf-8") as f:
            f.write(text)
    print(f"wrote {len(DOCS)} novel docs to {NOVEL_DIR}")


if __name__ == "__main__":
    write_novel()
