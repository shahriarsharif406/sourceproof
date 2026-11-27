"""Synthetic DEMO-SEED world: invented papers + recorded judgements.

IMPORTANT: nothing here is real scholarship. DOIs use 10.5555 (Crossref's documented test prefix) and the
venue is "SourceProof Demo Journal". Abstracts and judgements are hand-written fixtures so the app can run
fully offline. They are labelled "seeded demo data, not live" everywhere they surface.
"""
from __future__ import annotations

VENUE = "SourceProof Demo Journal"

# key -> paper
PAPERS = {
    "sleep": dict(
        doi="10.5555/sp-demo.1001", title="Short sleep and next-day memory recall in adolescents: a school-based experiment",
        authors=["Rivera", "Chen"], year=2019,
        abstract=("We tested whether one night of shortened sleep changes memory in 212 secondary school students. "
                  "Participants were randomly assigned to sleep either five or nine hours before a word-recall test. "
                  "Students in the five-hour condition recalled 18% fewer words the next morning than students in the nine-hour condition. "
                  "The difference was largest for students who normally slept less than seven hours on school nights. "
                  "These results suggest that even a single night of short sleep can measurably reduce next-day memory performance in adolescents.")),
    "feedback": dict(
        doi="10.5555/sp-demo.1002", title="Formative feedback and mathematics achievement in lower secondary classrooms",
        authors=["Okafor", "Lindqvist"], year=2021,
        abstract=("This study examines how written formative feedback relates to mathematics achievement across 38 lower secondary classrooms. "
                  "Teachers in the intervention group returned short comments with questions rather than marks on weekly problem sets. "
                  "Students in these classrooms gained 0.31 standard deviations more on an end-of-term test than students in comparison classrooms. "
                  "The benefit was concentrated among students who revised their work after reading the comments. "
                  "We conclude that feedback improves achievement mainly when students are given time and a reason to act on it.")),
    "trees": dict(
        doi="10.5555/sp-demo.1003", title="Street trees and afternoon surface temperature in dense urban neighbourhoods",
        authors=["Haddad", "Novak"], year=2018,
        abstract=("We measured afternoon surface temperatures along 60 streets in four dense neighbourhoods using thermal cameras. "
                  "Streets with continuous tree canopy were on average 4.2 degrees Celsius cooler than comparable streets without trees. "
                  "The cooling effect was strongest where canopy covered more than 40% of the street width. "
                  "Pavement colour and building height explained a smaller share of the variation. "
                  "Planting trees along existing roads may therefore be an effective way to reduce local heat exposure in cities.")),
    "coast": dict(
        doi="10.5555/sp-demo.1004", title="Rates of sandy coastline retreat under rising sea level: a multi-decade satellite analysis",
        authors=["Mbeki", "Larsen"], year=2020,
        abstract=("Using satellite images from 1990 to 2019, we mapped shoreline change along 1,400 kilometres of sandy coast. "
                  "About one third of the coastline retreated by more than half a metre per year, while a quarter advanced. "
                  "Retreat rates were higher where relative sea level rise exceeded three millimetres per year and where rivers delivered little sediment. "
                  "Human structures such as harbour walls altered shoreline change within about ten kilometres of their location. "
                  "Our findings show that sea level rise is only one of several drivers of coastline retreat.")),
    "retrieval": dict(
        doi="10.5555/sp-demo.1006", title="Spaced retrieval practice and long-term retention in first-year undergraduates",
        authors=["Tanaka", "Osei"], year=2017,
        abstract=("First-year undergraduates studied biology terms using either repeated rereading or spaced retrieval practice. "
                  "One week later, the retrieval group answered 24% more questions correctly than the rereading group. "
                  "After one month, the advantage was still present but smaller, at 15%. "
                  "Students rated retrieval practice as harder and less enjoyable, even though it produced better retention. "
                  "The results support using spaced retrieval in course design, alongside guidance that explains why the extra effort is worthwhile.")),
    "chapter": dict(
        doi="10.5555/sp-demo.1005", title="Handbook chapter on classroom assessment traditions", authors=["Pereira"], year=2015,
        abstract=None),
    "near": dict(
        doi="10.5555/sp-demo.1007", title="Sleep restriction and memory recall in teenagers", authors=["Alvarez"], year=2012,
        abstract=("Teenagers slept either normally or for a reduced time in a laboratory and then completed memory tasks. "
                  "Recall of word lists was lower after restricted sleep, but the sample was small and the effect varied widely between individuals. "
                  "We discuss limits of laboratory sleep manipulations for understanding school performance. "
                  "Larger field studies are needed before firm conclusions can be drawn about everyday sleep loss.")),
}

# APA references used by the sample essay
SAMPLE_REFS = {
    "sleep": "Rivera, M., & Chen, L. (2019). Short sleep and next-day memory recall in adolescents: a school-based experiment. SourceProof Demo Journal, 12(3), 101-118. https://doi.org/10.5555/sp-demo.1001",
    "feedback": "Okafor, N., & Lindqvist, S. (2021). Formative feedback and mathematics achievement in lower secondary classrooms. SourceProof Demo Journal, 14(1), 22-41.",
    "trees": "Haddad, R., & Novak, P. (2018). Street trees and afternoon surface temperature in dense urban neighbourhoods. SourceProof Demo Journal, 11(2), 55-70. https://doi.org/10.5555/sp-demo.1003",
    "fake": "Brandt, K., Silva, J., & Moreau, E. (2022). Sleep deprivation and recall in teenagers: a cohort study of secondary students. SourceProof Demo Journal, 15(4), 300-315.",
    "chapter": "Pereira, A. (2015). Handbook chapter on classroom assessment traditions. In Handbook of Demo Education. https://doi.org/10.5555/sp-demo.1005",
    "coast": "Mbeki, T., & Larsen, H. (2020). Rates of sandy coastline retreat under rising sea level: a multi-decade satellite analysis. SourceProof Demo Journal, 13(2), 77-96. https://doi.org/10.5555/sp-demo.1004",
}

SAMPLE_TEXT = (
    "Students who sleep too little remember less the next day (Rivera & Chen, 2019). "
    "Giving written comments instead of marks can raise mathematics results (Okafor & Lindqvist, 2021). "
    "Cities with more street trees tend to have lower rates of coastal erosion (Haddad & Novak, 2018). "
    "Teenagers who lose sleep also perform worse on exams a month later (Brandt et al., 2022). "
    "Teachers have used many different assessment traditions over the last century (Pereira, 2015). "
    "Sandy coastlines are retreating in many places, although sea level rise is not the only cause (Mbeki & Larsen, 2020).\n\n"
    "References\n" + "\n".join(SAMPLE_REFS[k] for k in ("sleep", "feedback", "trees", "fake", "chapter", "coast"))
)
# order of citations = order of sentences
SAMPLE_PAPER_KEYS = ["sleep", "feedback", "trees", "fake", "chapter", "coast"]
SAMPLE_EXPECTED = {"c1": "SUPPORTED", "c2": "SUPPORTED", "c3": "NOT_SUPPORTED", "c4": "NOT_FOUND", "c5": "UNVERIFIABLE", "c6": "SUPPORTED"}

# Case 2: pairs mode, IEEE-quoted titles, no DOIs
CASE2_TEXT = "\n".join([
    'Losing a night of sleep reduces how many words students recall the next morning. [M. Rivera and L. Chen, "Short sleep and next-day memory recall in adolescents: a school-based experiment," SourceProof Demo Journal, 2019]',
    'Comments without marks can lift mathematics achievement in lower secondary school. [N. Okafor and S. Lindqvist, "Formative feedback and mathematics achievement in lower secondary classrooms," SourceProof Demo Journal, 2021]',
    'Practising retrieval at spaced intervals helps first-year students remember more a week later. [K. Tanaka and E. Osei, "Spaced retrieval practice and long-term retention in first-year undergraduates," SourceProof Demo Journal, 2017]',
    'Feedback proves that all students always improve their mathematics results. [N. Okafor and S. Lindqvist, "Formative feedback and mathematics achievement in lower secondary classrooms," SourceProof Demo Journal, 2021]',
    'Shade from trees cools streets in the afternoon. [K. Tanaka and E. Osei, "Spaced retrieval practice and long-term retention in first-year undergraduates," SourceProof Demo Journal, 2017]',
])
CASE2_PAPER_KEYS = ["sleep", "feedback", "retrieval", "feedback", "retrieval"]
CASE2_EXPECTED = {"c1": "SUPPORTED", "c2": "SUPPORTED", "c3": "SUPPORTED", "c4": "PARTIAL", "c5": "NOT_SUPPORTED"}

# recorded judgements: (sample|case2, cid) -> (label, quote sentence index in abstract or None, reason, confidence)
RECORDED = {
    ("sample", "c1"): ("SUPPORTED", 2, "The abstract reports that students who slept less recalled fewer words the next morning.", 0.93),
    ("sample", "c2"): ("SUPPORTED", 2, "Students given comments instead of marks gained more on the end-of-term maths test.", 0.88),
    ("sample", "c3"): ("NOT_SUPPORTED", None, "The abstract is about street trees and heat, not about coastal erosion.", 0.95),
    ("sample", "c6"): ("SUPPORTED", 4, "The abstract says sea level rise is only one of several drivers of coastline retreat.", 0.9),
    ("case2", "c1"): ("SUPPORTED", 2, "Students with five hours of sleep recalled fewer words the next morning.", 0.94),
    ("case2", "c2"): ("SUPPORTED", 2, "Classrooms using comments without marks gained more in maths.", 0.9),
    ("case2", "c3"): ("SUPPORTED", 1, "The retrieval group answered more questions correctly after one week.", 0.91),
    ("case2", "c4"): ("PARTIAL", 4, "The abstract says feedback helps mainly when students act on it, not that all students always improve.", 0.81),
    ("case2", "c5"): ("NOT_SUPPORTED", None, "The abstract is about spaced retrieval practice, not about trees or street temperature.", 0.96),
}
