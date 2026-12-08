"""API-schema's. Veldbeschrijvingen komen in de OpenAPI-documentatie, zodat een agent
zonder extra uitleg begrijpt wat elk veld betekent."""
from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, HttpUrl  # noqa: F401


class Category(str, Enum):
    car = "car"
    house = "house"
    sustainable = "sustainable"
    other = "other"


class Status(str, Enum):
    idea = "idea"
    research = "research"
    quote = "quote"
    planned = "planned"
    in_progress = "in_progress"
    done = "done"
    dropped = "dropped"


class Urgency(str, Enum):
    must = "must"
    soon = "soon"
    wish = "wish"


class ProConKind(str, Enum):
    pro = "pro"
    con = "con"


CATEGORY_DOC = "Categorie: `car` (auto), `house` (huis en onderhoud), `sustainable` (verduurzaming), `other` (overig)."
STATUS_DOC = (
    "Fase van het project: `idea` (idee), `research` (uitzoeken), `quote` (offertes opvragen), "
    "`planned` (besloten en ingepland), `in_progress` (bezig), `done` (klaar), `dropped` (afgevallen)."
)
URGENCY_DOC = (
    "Hoe dringend: `must` (moet, bijv. kapotte cv-ketel), `soon` (moet binnenkort), "
    "`wish` (wens, bijv. nieuwe keuken)."
)
VALUE_DOC = "Hoeveel waarde het project toevoegt, 1 (weinig) t/m 5 (heel veel)."
CENTS_DOC = "Bedrag in hele eurocenten (EUR). Voorbeeld: 650000 = € 6.500,00."


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Gebruikers en authenticatie ----------


class UserOut(Orm):
    id: int
    name: str
    email: str
    created_at: datetime


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Sanne"])
    email: str = Field(min_length=3, max_length=200, examples=["sanne@example.com"])
    password: str = Field(min_length=8, max_length=200, description="Minimaal 8 tekens.")


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: str
    password: str


class LoginOut(BaseModel):
    token: str = Field(description="Sessietoken. Stuur mee als `Authorization: Bearer <token>`.")
    expires_at: datetime
    user: UserOut


class SetupStatus(BaseModel):
    needs_setup: bool = Field(description="True zolang er nog geen gebruiker bestaat.")


class TokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Claude agent"])


class TokenOut(Orm):
    id: int
    name: str
    prefix: str = Field(description="Eerste tekens van het token, om het te herkennen.")
    created_at: datetime
    last_used_at: datetime | None


class TokenCreated(TokenOut):
    token: str = Field(description="Het volledige token. Wordt maar één keer getoond.")


# ---------- Offertes ----------


class QuoteBase(BaseModel):
    supplier: str = Field(min_length=1, max_length=200, description="Naam van de leverancier.")
    amount_cents: int = Field(ge=0, description="Bedrag van de offerte incl. btw. " + CENTS_DOC)
    quote_date: date | None = Field(None, description="Datum van de offerte.")
    valid_until: date | None = Field(None, description="Offerte is geldig tot en met deze datum.")
    chosen: bool = Field(False, description="True als dit de gekozen offerte is. Maximaal één per project.")
    note: str = Field("", max_length=5000)


class QuoteCreate(QuoteBase):
    pass


class QuoteUpdate(BaseModel):
    supplier: str | None = Field(None, min_length=1, max_length=200)
    amount_cents: int | None = Field(None, ge=0, description=CENTS_DOC)
    quote_date: date | None = None
    valid_until: date | None = None
    chosen: bool | None = None
    note: str | None = Field(None, max_length=5000)


class QuoteOut(QuoteBase, Orm):
    id: int
    project_id: int
    attachment_name: str | None = Field(None, description="Bestandsnaam van de bijlage (bijv. PDF), als die er is.")
    attachment_url: str | None = Field(None, description="Pad om de bijlage te downloaden.")
    expired: bool = Field(False, description="True als `valid_until` in het verleden ligt.")


# ---------- Plus- en minpunten ----------


class ProConBase(BaseModel):
    kind: ProConKind = Field(description="`pro` (pluspunt) of `con` (minpunt).")
    text: str = Field(min_length=1, max_length=500)
    weight: int = Field(2, ge=1, le=3, description="Gewicht: 1 (klein), 2 (normaal), 3 (zwaar).")


class ProConCreate(ProConBase):
    pass


class ProConUpdate(BaseModel):
    kind: ProConKind | None = None
    text: str | None = Field(None, min_length=1, max_length=500)
    weight: int | None = Field(None, ge=1, le=3)


class ProConOut(ProConBase, Orm):
    id: int
    project_id: int


# ---------- Duurzaamheid ----------


class SustainabilityIn(BaseModel):
    investment_cents: int | None = Field(
        None,
        ge=0,
        description="Totale investering. Leeg = automatisch uit gekozen offerte of kostenraming. " + CENTS_DOC,
    )
    subsidy_cents: int = Field(0, ge=0, description="Subsidie of teruggave (ISDE, btw, gemeente). " + CENTS_DOC)
    annual_savings_cents: int | None = Field(None, ge=0, description="Verwachte besparing per jaar. " + CENTS_DOC)
    lifetime_years: int | None = Field(None, ge=1, le=100, description="Verwachte levensduur in jaren.")
    note: str = Field("", max_length=5000, description="Aannames, bijv. energieprijs of verbruik.")


class SustainabilityOut(SustainabilityIn, Orm):
    investment_cents: int | None = Field(None, description="Ingevulde investering (kan leeg zijn).")


class PaybackOut(BaseModel):
    investment_cents: int | None = Field(description="Gebruikte investering voor de berekening. " + CENTS_DOC)
    investment_source: str = Field(
        description="Waar de investering vandaan komt: `manual`, `chosen_quote`, `estimate` (midden van min/max), `quotes` of `unknown`."
    )
    net_investment_cents: int | None = Field(description="Investering min subsidie.")
    payback_years: float | None = Field(description="Terugverdientijd in jaren = netto investering / besparing per jaar.")
    lifetime_net_savings_cents: int | None = Field(
        description="Besparing over de levensduur min netto investering (negatief = verdient zich niet terug)."
    )
    pays_back_within_lifetime: bool | None


# ---------- Projecten ----------


class ProjectBase(BaseModel):
    title: str = Field(min_length=1, max_length=200, examples=["Thuisbatterij"])
    category: Category = Field(Category.other, description=CATEGORY_DOC)
    description: str = Field("", max_length=20000)
    status: Status = Field(Status.idea, description=STATUS_DOC)
    urgency: Urgency = Field(Urgency.wish, description=URGENCY_DOC)
    value_score: int = Field(3, ge=1, le=5, description=VALUE_DOC)
    target_date: date | None = Field(None, description="Gewenste datum of deadline.")
    target_note: str = Field("", max_length=200, description='Vrije omschrijving van de timing, bijv. "voor de zomer".')
    cost_min_cents: int | None = Field(None, ge=0, description="Kostenraming, ondergrens. " + CENTS_DOC)
    cost_max_cents: int | None = Field(None, ge=0, description="Kostenraming, bovengrens. " + CENTS_DOC)
    link: str = Field("", max_length=1000, description="Link naar product, artikel of foto.")


class ProjectCreate(ProjectBase):
    sustainability: SustainabilityIn | None = Field(
        None, description="Optioneel: gegevens voor de terugverdientijd (vooral voor `sustainable`)."
    )


class ProjectUpdate(BaseModel):
    """Alle velden optioneel; alleen meegestuurde velden worden gewijzigd."""

    title: str | None = Field(None, min_length=1, max_length=200)
    category: Category | None = Field(None, description=CATEGORY_DOC)
    description: str | None = Field(None, max_length=20000)
    status: Status | None = Field(None, description=STATUS_DOC)
    urgency: Urgency | None = Field(None, description=URGENCY_DOC)
    value_score: int | None = Field(None, ge=1, le=5, description=VALUE_DOC)
    target_date: date | None = None
    target_note: str | None = Field(None, max_length=200)
    cost_min_cents: int | None = Field(None, ge=0, description=CENTS_DOC)
    cost_max_cents: int | None = Field(None, ge=0, description=CENTS_DOC)
    link: str | None = Field(None, max_length=1000)


class ExpectedCost(BaseModel):
    min_cents: int | None
    max_cents: int | None
    source: str = Field(
        description="`chosen_quote` (gekozen offerte), `estimate` (eigen raming), `quotes` (bandbreedte van offertes) of `unknown`."
    )


class ProjectSummaryOut(ProjectBase, Orm):
    """Project zoals in de lijst."""

    id: int
    created_at: datetime
    updated_at: datetime
    created_by: str | None = Field(None, description="Naam van wie het project aanmaakte.")
    updated_by: str | None = Field(None, description="Naam van wie het project als laatste wijzigde.")
    expected_cost: ExpectedCost
    quote_count: int
    pro_count: int
    con_count: int
    pro_con_balance: int = Field(description="Som van gewichten pluspunten min minpunten.")
    payback_years: float | None = Field(None, description="Terugverdientijd in jaren, als berekend.")
    priority_rank: int = Field(description="Positie in de geprioriteerde lijst (1 = belangrijkst).")


class ProjectOut(ProjectSummaryOut):
    """Volledig project met offertes, punten en duurzaamheid."""

    quotes: list[QuoteOut]
    pros_cons: list[ProConOut]
    sustainability: SustainabilityOut | None
    payback: PaybackOut | None


# ---------- Overzicht ----------


class YearUrgencyTotals(BaseModel):
    min_cents: int
    max_cents: int
    count: int


class YearTotals(BaseModel):
    year: int | None = Field(description="Jaar van de gewenste datum; null = nog geen datum.")
    must: YearUrgencyTotals
    soon: YearUrgencyTotals
    wish: YearUrgencyTotals
    total: YearUrgencyTotals
    unknown_cost_count: int = Field(description="Aantal projecten zonder bekende kosten.")


class SummaryOut(BaseModel):
    open_project_count: int
    by_year: list[YearTotals] = Field(description="Geplande uitgaven van open projecten per jaar, naar urgentie.")
    by_status: dict[str, int]
    top_priorities: list[ProjectSummaryOut] = Field(description="De open projecten in volgorde van prioriteit (max 10).")
