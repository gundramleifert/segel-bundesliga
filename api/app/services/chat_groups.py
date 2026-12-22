"""An event's chat groups and its officials' phone list — Stories VA-16, S-10 (#72).

The groups stay on WhatsApp; the event keeps their links (``Event.chat_groups``), and
each link is shown only to its group, asked of the model (``app/authz.py``):

* *umpires* — ``jury`` on the event;
* *organization* — ``race_officer`` or ``helper`` on the event;
* *sailors* — whoever sails there: named in one of its crews (``EventCrew``), or in the
  squad of a team entered in the event itself — the event context's ``sailor`` (Z-8);
* all three — its ``manager``s, who keep them.

The officials' phone list is for the organizers alone: everyone holding ``jury``,
``race_officer`` or ``helper`` **directly** on the event, with the number they gave
themselves (``Person.phone``) — those working every event through the series or the site
are not this event's people.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.models import (
    ChatGroup,
    Event,
    EventCrew,
    ObjectType,
    Person,
    Relation,
    Team,
    TeamMembership,
    TeamStatus,
    User,
)
from app.problems import Problem
from app.services.grants import grants_on
from app.services.people import person_for

#: Who belongs to a group by the model; the sailors are no relation (``_sails_at``).
GROUP_RELATIONS: dict[ChatGroup, tuple[Relation, ...]] = {
    ChatGroup.UMPIRES: (Relation.JURY,),
    ChatGroup.ORGANIZATION: (Relation.RACE_OFFICER, Relation.HELPER),
}

#: Whose numbers the organizers see: the event's own officials.
OFFICIALS: tuple[Relation, ...] = (Relation.JURY, Relation.RACE_OFFICER, Relation.HELPER)

_MAX_LINK = 500
_PHONE = re.compile(r"\+?[0-9 ()/-]+")


async def _sails_at(session: AsyncSession, user: User, event: Event) -> bool:
    person = await person_for(session, user)
    crewed = exists().where(EventCrew.event_id == event.id, EventCrew.person_id == person.id)
    in_squad = (
        exists()
        .where(TeamMembership.team_id == Team.id)
        .where(
            TeamMembership.person_id == person.id,
            Team.event_id == event.id,
            Team.status == TeamStatus.ACCEPTED,
        )
    )
    return bool((await session.execute(select(crewed | in_squad))).scalar())


async def visible(session: AsyncSession, user: User | None, event: Event) -> dict[ChatGroup, str]:
    """The links of the groups this person belongs to — none for a guest."""
    links = {ChatGroup(g): url for g, url in (event.chat_groups or {}).items() if url}
    if user is None or not links:
        return {}
    if authz.check(user, Relation.MANAGER, on=event):
        return links
    shown = {
        group: url
        for group, url in links.items()
        if group in GROUP_RELATIONS and authz.check(user, *GROUP_RELATIONS[group], on=event)
    }
    if ChatGroup.SAILORS in links and await _sails_at(session, user, event):
        shown[ChatGroup.SAILORS] = links[ChatGroup.SAILORS]
    return shown


def set_links(event: Event, links: dict[ChatGroup, str | None]) -> None:
    """Replaces the event's links; an empty one removes it. Only ``https://`` addresses:
    a link is clicked by every member of a group, and ``javascript:`` is not a group."""
    kept: dict[str, str] = {}
    for group, url in links.items():
        url = (url or "").strip()
        if not url:
            continue
        if not url.startswith("https://") or len(url) > _MAX_LINK or any(c.isspace() for c in url):
            raise Problem(
                422,
                "chat-link-invalid",
                "A chat group's link is an https:// address.",
                group=group.value,
            )
        kept[group.value] = url
    event.chat_groups = kept or None


def checked_phone(text: str | None) -> str | None:
    """A phone number as the person typed it, trimmed — or ``None`` for an empty one.
    Digits, spaces and ``+ ( ) / -``, with 6 to 15 digits (E.164's longest)."""
    text = (text or "").strip()
    if not text:
        return None
    digits = sum(c.isdigit() for c in text)
    if not _PHONE.fullmatch(text) or not 6 <= digits <= 15 or len(text) > 32:
        raise Problem(422, "phone-invalid", "A phone number is digits, with + ( ) / - allowed.")
    return text


@dataclass
class Official:
    person_id: int
    name: str
    phone: str | None
    relations: list[Relation] = field(default_factory=list)


async def officials(session: AsyncSession, event: Event) -> list[Official]:
    """The event's own jury, race officers and helpers, with their phone numbers."""
    held: dict[int, list[Relation]] = {}
    for grant in await grants_on(session, ObjectType.EVENT, event.id):
        if grant.relation in OFFICIALS:
            held.setdefault(grant.user_id, []).append(Relation(grant.relation))
    if not held:
        return []
    people = (await session.execute(select(Person).where(Person.user_id.in_(held)))).scalars().all()
    rows = [
        Official(
            person_id=p.id,
            name=p.full_name,
            phone=p.phone,
            relations=sorted(held[p.user_id], key=OFFICIALS.index),
        )
        for p in people
    ]
    return sorted(rows, key=lambda row: (OFFICIALS.index(row.relations[0]), row.name))
