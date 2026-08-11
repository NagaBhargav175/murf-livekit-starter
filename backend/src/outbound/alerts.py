"""The hazard catalogue Rakshak calls out on, and the household it calls.

Every alert carries the three things an outbound call has to say before it has
earned any of the recipient's attention: who is calling, why they are calling
this particular household, and the one thing to do about it right now.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import Enum

# Who the call says it is from. Defaults to this project's own identity.
#
# Substituting a real authority's name here means placing automated calls in
# that authority's voice, so only do it for an authority that has actually
# authorised the campaign.
AUTHORITY_HI = os.getenv("ALERT_AUTHORITY_HI", "आपदा चेतावनी सेवा")
AUTHORITY_EN = os.getenv("ALERT_AUTHORITY_EN", "the disaster alert service")


class Severity(str, Enum):
    """How hard the call pushes, and how hard the dialer retries."""

    CRITICAL = "critical"  # act now - threat to life within hours
    WARNING = "warning"  # prepare - hazard likely, time to move
    ADVISORY = "advisory"  # be aware - follow-ups and welfare calls


@dataclass(frozen=True)
class Alert:
    """One hazard, in the words the agent will actually speak."""

    key: str
    hazard_hi: str
    hazard_en: str
    severity: Severity

    # Sentence two of the call: why this household is being rung. Supports the
    # {district} and {window} placeholders.
    reason_hi: str

    # The single most important action, said before anything is asked.
    action_hi: str

    # What to establish once the alert has landed, in order.
    checklist_hi: tuple[str, ...]

    # How far out the hazard is, when the caller does not override it.
    default_window_hi: str = "अगले कुछ घंटों में"

    @property
    def is_critical(self) -> bool:
        return self.severity is Severity.CRITICAL


ALERTS: dict[str, Alert] = {
    "flood": Alert(
        key="flood",
        hazard_hi="बाढ़",
        hazard_en="flood",
        severity=Severity.CRITICAL,
        reason_hi=(
            "{district} ज़िले में {window} बाढ़ का पानी आने की चेतावनी जारी हुई है, "
            "और आपका इलाक़ा उसी ज़ोन में आता है"
        ),
        action_hi=(
            "अभी अपने घर की सबसे ऊपरी मंज़िल पर या किसी ऊँची जगह पर चले जाइए, "
            "और बहते पानी में पैदल या गाड़ी से मत जाइए"
        ),
        checklist_hi=(
            "क्या इस समय आप और आपके घर के सब लोग सुरक्षित हैं",
            "घर में कुल कितने लोग हैं, और उनमें बच्चे, बुज़ुर्ग, बीमार या गर्भवती महिला कितने हैं",
            "क्या आप खुद ऊँची जगह तक जा सकते हैं, या रेस्क्यू टीम की ज़रूरत है",
            "क्या पीने का साफ़ पानी, खाना और फ़ोन में चार्ज है",
        ),
        default_window_hi="अगले छह घंटों में",
    ),
    "urban_flood": Alert(
        key="urban_flood",
        hazard_hi="शहरी बाढ़",
        hazard_en="urban flooding",
        severity=Severity.CRITICAL,
        # A city does not flood the way a village does. It floods through
        # overflowing nalas and underpasses, so the warning has to name those
        # instead of telling someone in a colony to move to higher ground.
        reason_hi=(
            "{district} में {window} बहुत तेज़ बारिश की चेतावनी है, नाले उफ़न सकते हैं "
            "और नीचे वाले इलाक़ों में पानी भर सकता है, और आपका इलाक़ा उन्हीं में है"
        ),
        action_hi=(
            "आज बाहर निकलना टाल दीजिए, और अगर निकलना ज़रूरी हो तो अंडरपास और "
            "भरे हुए रास्तों से बिल्कुल मत जाइए, वहाँ पानी दिखने से कहीं गहरा होता है"
        ),
        checklist_hi=(
            "क्या इस समय आप और आपके घर के सब लोग सुरक्षित हैं",
            "क्या आपके घर या गली में पानी भरना शुरू हो गया है",
            "घर में कुल कितने लोग हैं, और उनमें बच्चे, बुज़ुर्ग या बीमार कितने हैं",
            "क्या ग्राउंड फ़्लोर पर बिजली का मेन स्विच बंद करने की ज़रूरत है",
        ),
        default_window_hi="अगले तीन-चार घंटों में",
    ),
    "dam_release": Alert(
        key="dam_release",
        hazard_hi="बाँध से पानी छोड़ा जाना",
        hazard_en="dam water release",
        severity=Severity.CRITICAL,
        reason_hi=(
            "{district} में बाँध से {window} पानी छोड़ा जाएगा, जिससे नदी किनारे के "
            "इलाक़ों में अचानक पानी भर सकता है"
        ),
        action_hi=(
            "नदी के किनारे से तुरंत दूर हट जाइए और अपने मवेशियों को भी ऊँची जगह पर ले जाइए"
        ),
        checklist_hi=(
            "क्या आपका घर नदी के कितना पास है",
            "घर में कुल कितने लोग हैं, और उनमें बच्चे, बुज़ुर्ग या बीमार कितने हैं",
            "क्या आपके पास ऊँची जगह तक जाने का साधन है",
        ),
        default_window_hi="आज रात",
    ),
    "cyclone": Alert(
        key="cyclone",
        hazard_hi="चक्रवात",
        hazard_en="cyclone",
        severity=Severity.CRITICAL,
        reason_hi=(
            "{district} ज़िले में {window} चक्रवात के टकराने की चेतावनी है, "
            "और तेज़ हवाओं के साथ भारी बारिश हो सकती है"
        ),
        action_hi=(
            "आज ही नज़दीकी चक्रवात आश्रय स्थल में चले जाइए, और ज़रूरी कागज़ात, "
            "दवाइयाँ और पीने का पानी साथ रखिए"
        ),
        checklist_hi=(
            "क्या आप जानते हैं कि आपका सबसे नज़दीकी आश्रय स्थल कहाँ है",
            "घर में कुल कितने लोग हैं, और उनमें बच्चे, बुज़ुर्ग या बीमार कितने हैं",
            "क्या आपके पास वहाँ तक जाने का कोई साधन है",
            "क्या आपके पास दो दिन का खाना, पानी और दवाइयाँ हैं",
        ),
        default_window_hi="कल सुबह तक",
    ),
    "landslide": Alert(
        key="landslide",
        hazard_hi="भूस्खलन",
        hazard_en="landslide",
        severity=Severity.CRITICAL,
        reason_hi=(
            "{district} ज़िले में लगातार बारिश के बाद {window} पहाड़ी ढलानों पर "
            "भूस्खलन का ख़तरा है, और आपका इलाक़ा उसी में आता है"
        ),
        action_hi=(
            "ढलान के नीचे वाले कमरों में मत रहिए, और अगर ज़मीन में दरार या "
            "पत्थर गिरने की आवाज़ आए तो तुरंत समतल जगह पर हट जाइए"
        ),
        checklist_hi=(
            "क्या आपके घर के आसपास ज़मीन में कोई नई दरार दिखी है",
            "घर में कुल कितने लोग हैं",
            "क्या आपके गाँव से बाहर निकलने का रास्ता अभी खुला है",
        ),
        default_window_hi="अगले चौबीस घंटों में",
    ),
    "earthquake_aftershock": Alert(
        key="earthquake_aftershock",
        hazard_hi="भूकंप के बाद के झटके",
        hazard_en="earthquake aftershock",
        severity=Severity.WARNING,
        reason_hi=(
            "{district} ज़िले में कल के भूकंप के बाद {window} और झटके आ सकते हैं, "
            "और कमज़ोर हो चुकी दीवारें गिर सकती हैं"
        ),
        action_hi=(
            "अगर आपके घर की दीवारों में दरार आई है तो अंदर मत सोइए, "
            "और झटका आने पर किसी मज़बूत मेज़ के नीचे छिप जाइए"
        ),
        checklist_hi=(
            "क्या आपके घर की दीवारों या छत में दरार आई है",
            "क्या घर में कोई घायल है",
            "घर में कुल कितने लोग हैं",
        ),
        default_window_hi="अगले दो दिनों में",
    ),
    "heatwave": Alert(
        key="heatwave",
        hazard_hi="लू",
        hazard_en="heatwave",
        severity=Severity.WARNING,
        reason_hi=(
            "{district} ज़िले में {window} भीषण लू चलने की चेतावनी है, और तापमान "
            "ख़तरनाक स्तर तक जा सकता है"
        ),
        action_hi=(
            "दोपहर बारह से चार बजे तक बाहर मत निकलिए, और थोड़ी-थोड़ी देर में "
            "पानी पीते रहिए चाहे प्यास न लगे"
        ),
        checklist_hi=(
            "क्या घर में कोई बुज़ुर्ग, छोटा बच्चा या बीमार व्यक्ति है",
            "क्या आपके घर में पीने का ठंडा पानी है",
            "क्या घर में किसी को बाहर धूप में काम करने जाना पड़ता है",
        ),
        default_window_hi="अगले तीन दिनों तक",
    ),
    "welfare_check": Alert(
        key="welfare_check",
        hazard_hi="हाल-चाल",
        hazard_en="welfare check",
        severity=Severity.ADVISORY,
        reason_hi=(
            "{district} ज़िले में हाल की आपदा के बाद आपका घर उन घरों की सूची में है "
            "जिनका हाल-चाल हम दोबारा पूछ रहे हैं"
        ),
        action_hi=(
            "अगर आपको अभी किसी भी तरह की मदद चाहिए तो मुझे बताइए, "
            "मैं आपकी बात स्थानीय टीम तक पहुँचा दूँगी"
        ),
        checklist_hi=(
            "क्या इस समय आप और आपके घर के सब लोग सुरक्षित हैं",
            "क्या पीने का साफ़ पानी और खाना है",
            "क्या किसी को दवा या डॉक्टर की ज़रूरत है",
            "क्या घर रहने लायक़ है, या कोई नुक़सान हुआ है",
        ),
        default_window_hi="",
    ),
}


def get_alert(key: str) -> Alert:
    """Look up an alert, with a listing of the valid keys when it is missing."""
    try:
        return ALERTS[key]
    except KeyError:
        valid = ", ".join(sorted(ALERTS))
        raise KeyError(f"unknown alert '{key}'. Valid alerts: {valid}") from None


@dataclass
class Recipient:
    """One household on the district register."""

    phone: str
    name: str = ""
    district: str = ""
    village: str = ""
    language: str = "hi"

    # Anything the register already knows that should change how the call goes,
    # e.g. "अकेली बुज़ुर्ग महिला" or "घर में दिव्यांग सदस्य".
    notes: str = ""

    # Set by the dialer so the agent can say "this is my second attempt".
    attempt: int = 1

    def to_dict(self) -> dict[str, object]:
        return {
            "phone": self.phone,
            "name": self.name,
            "district": self.district,
            "village": self.village,
            "language": self.language,
            "notes": self.notes,
            "attempt": self.attempt,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> Recipient:
        return cls(
            phone=str(raw.get("phone", "")).strip(),
            name=str(raw.get("name", "")).strip(),
            district=str(raw.get("district", "")).strip(),
            village=str(raw.get("village", "")).strip(),
            language=str(raw.get("language", "hi")).strip() or "hi",
            notes=str(raw.get("notes", "")).strip(),
            attempt=int(raw.get("attempt", 1) or 1),
        )

    @property
    def address_hi(self) -> str:
        """How the agent refers to where they live, if it knows."""
        parts = [p for p in (self.village, self.district) if p]
        return ", ".join(parts)

    @property
    def salutation_hi(self) -> str:
        """What the agent calls them. Falls back to a neutral, respectful form."""
        return self.name if self.name else "जी"


@dataclass
class DialRequest:
    """Everything one outbound call needs, passed as LiveKit job metadata.

    The dialer builds this, serialises it, and the agent reads it back out of
    ``ctx.job.metadata`` to decide that it is placing a call rather than
    answering one.
    """

    phone_number: str
    alert_key: str
    recipient: Recipient
    trunk_id: str = ""
    window_hi: str = ""
    call_id: str = ""
    extras: dict = field(default_factory=dict)

    @property
    def alert(self) -> Alert:
        return get_alert(self.alert_key)

    @property
    def window(self) -> str:
        return self.window_hi or self.alert.default_window_hi

    def to_dict(self) -> dict[str, object]:
        return {
            "phone_number": self.phone_number,
            "alert": self.alert_key,
            "recipient": self.recipient.to_dict(),
            "trunk_id": self.trunk_id,
            "window_hi": self.window_hi,
            "call_id": self.call_id,
            "extras": self.extras,
        }

    @classmethod
    def from_dict(cls, raw: dict) -> DialRequest:
        recipient_raw = raw.get("recipient") or {}
        phone = str(raw.get("phone_number") or recipient_raw.get("phone") or "").strip()
        recipient = Recipient.from_dict({"phone": phone, **recipient_raw})
        return cls(
            phone_number=phone,
            alert_key=str(raw.get("alert", "")).strip(),
            recipient=recipient,
            trunk_id=str(raw.get("trunk_id", "")).strip(),
            window_hi=str(raw.get("window_hi", "")).strip(),
            call_id=str(raw.get("call_id", "")).strip(),
            extras=raw.get("extras") or {},
        )
