"""The profile goes by one name wherever the site sends a member to it.

Russian hints called it the member's cabinet while the menu and the page's heading said "profile",
and the coach's guide had to explain that the two were one page. Russian and Kazakh now call the page
itself the member's cabinet, and every hint that sends a member there names it as the menu does.
"""

import pytest
from django.utils import translation
from django.utils.translation import gettext, ngettext, pgettext

# The page's name: a context of its own keeps a package's own "Profile" (Wagtail's admin has one) apart
PAGE = ("a member's own page", "Profile")

# The hints and buttons that send a member to the page, and the privacy policy's lines that tell where a
# member changes what is kept; those about the profile's data ("Edit profile", "Complete your profile to
# register") speak of the data, not of the page, and keep it.
SENT_THERE = [
    "To your profile",
    # Training (issue #712): ending a mentorship, and connecting intervals.icu, are done in the profile
    "Your mentor now handles your training too, besides your registrations and photos: they plan your workouts, bring "
    "them from your intervals.icu and read your rides there through your connection, log your weight, and see your "
    "progress and records. If you do not want that, end the mentorship in your profile.",
    "Connect intervals.icu in your profile first.",
    "Confirm your email address: until then you cannot enter races, add events or comment. Look for the "
    "letter in your inbox, or send it again from your profile.",
    "Choose your sports, event types and places in your profile or straight from the calendar filter, and "
    "the calendar, list and map will open with them.",
    "Add your name, gender and date of birth to your profile: race entries will be filled in for you.",
    "Stop this reminder for good? You can still change it in your profile at any time.",
    "Your profile has no Strava link. Add it in your profile so it fills in here automatically.",
    "Your request waits until %(name)s accepts it. You can take it back in your profile at any time.",
    "The start list gives you no bib at this event. Name yours, and its photos will be here and in your "
    "profile; only a bib from the start list lets you mark them.",
    "A bib for a person without an account you added: their photos will be here and in your profile.",
    "An organizer's and an admin's powers stay on the site: tying a race to an event and opening a Discord room are "
    "done here. You can revoke the app's access in your profile, in the virtual rides section.",
    "Connect Strava in your profile first",
    "Connect intervals.icu in your profile first",
    "Connect the service in your profile first",
    "Fill them in your profile",
    "Found a mistake, or know how to make the rating more accurate? Tell the site owners in your profile.",
    "Open your profile",
    "Add yours and those of the people you added without an account in your profile; ask the members you manage "
    "to complete their own profiles.",
    "We keep your data while your account exists. You can edit or clear most of it yourself in your profile "
    "at any time, and you can disconnect a linked Google, GitHub or Strava account from that service's "
    "settings.",
    "<strong>Deleting your account.</strong> You can delete your account yourself at any time: the button is in "
    "your profile, under My details. The site asks for your password -- or, if your account has none, for a tick -- "
    "and deletes the account at once; this cannot be undone. Deleted with it are your details, including any "
    "identifier and name received from Google, GitHub, Strava and intervals.icu, your virtual rides and training, the "
    "tracks of your races and the times taken from them, your registrations for races to come, your comments, your "
    "articles and news not yet published, and the people without an account you added. If you let us send your rides "
    "to Strava, we also revoke that access.",
    "We may remove content or restrict an account that breaks these terms. You can delete your account yourself in "
    "your profile at any time. Your events and the news and articles you published stay on the site without an "
    "author: if any of them should not, first delete it or ask us to.",
    "<strong>People who manage your registrations, photos and training.</strong> You may let another member "
    "manage your race registrations, race photos and training: they send you a link, you allow it on the page it "
    "opens, and they accept your request. That member then sees your last name, first name, date of birth, "
    "gender, city and team, and the Strava link an event's form may ask for, but never your email address; they "
    "can register you for events, change and cancel your registrations, and see and mark your race photos. In "
    "Training they plan your workouts, bring them from your intervals.icu and read your rides there through your "
    "connection, see your weight, FTP, heart rate, progress and records, and may log your weight and delete its "
    "entries. Either of you can end this in the profile at any time: from then on that member sees nothing of "
    "yours and can do nothing for you, and the registrations they made stay yours.",
    "<strong>Virtual rides.</strong> When you are signed in, the rides you finish on the virtual ride page "
    "are saved to your profile: the route, time, distance, speed, power, cadence and heart rate -- with the "
    "intervals between its beats when you turn on Write HRV there --, and the track of your position along "
    "the route. The settings you choose on that page -- your height, weight and maximum heart rate, your bike"
    " and trainer, your own plan and the like -- are kept with your profile too, so that the page shows them "
    "on every device you sign in on. While you are on that page, other signed-in members see your name, what "
    "you are riding and where you are on the route, and, when your profile says you are a woman, a woman on "
    "the bike. If you connect Strava, or sign in with it -- one and the same connection --, Strava asks you "
    "to allow uploading your activities and reading them, and you may turn either off there; while uploading "
    "is allowed we keep the access Strava gives us and use it to upload each ride you finish as a virtual "
    "ride. Only if you also turn on Strava live segments there does the same access read your starred "
    "segments and your own times on them while you ride, for your page alone: we keep none of it and read "
    "nothing else of your Strava activities. You can disconnect Strava in your profile at any time once you "
    "can sign in another way: we then revoke that access, and Strava no longer signs you in.",
    "<strong>Strava and intervals.icu.</strong> For each of them your profile shows whether it is connected, and "
    "a connected one gets the rides you finish, those finished before you connected it too. If you connect "
    "intervals.icu, you give us your API key from intervals.icu: we check it with intervals.icu and keep it "
    "encrypted. We also keep your athlete identifier and name there, to show which account is connected. We use "
    "the key only from our server. With it we send there your rides and the workouts you choose to send. "
    "While you have the virtual ride open, we read the workouts planned in your intervals.icu "
    "calendar for today and the next seven days, with the steps and the FTP of the one you pick, and keep none of "
    "them. When you or your mentor opens Training, we read your cycling activities and keep their sums -- date, "
    "time, distance, climb, work, calories, heart rate and best powers --, never the track; we also keep the FTP "
    "intervals.icu gives your rides and the planned workouts brought from there. We never show the key again. "
    "Disconnecting intervals.icu in your profile deletes the key; what was read stays with your account.",
    "<strong>Sign-in through Google, GitHub or Strava.</strong> If you use one of these buttons, the service "
    "sends us its profile of you, of which we keep only your identifier with it and your name -- from Google "
    "also your email address, from GitHub also your login and the address of your profile there -- to create "
    "or sign in to your account and to show in your profile which account is linked. From Strava we keep your"
    " athlete identifier and name; signing in with Strava is also its connection for your virtual rides, "
    "described under Virtual rides below.",
    # repeating an event (issue #613): the form's line, the mail, the terms of use and the privacy policy
    "The author's profile forbids other members to repeat any of their events.",
    "To keep them from repeating any of your events, or to stop these mails, change the settings in your profile: "
    "%(profile_url)s",
    "Unless you forbid it on the event's form or for all your events in your profile, other members may repeat a "
    "public event you published: publish a copy of it, with its text, picture and route, as their own event on "
    "another day.",
    "<strong>Repeats of your events.</strong> Other members may repeat a public event you published, unless you "
    "forbid it on the event's form or for all your events in your profile: they publish a copy of it, with its "
    "text, picture and route, as their own event on another day. The copy is theirs and stays when you delete your "
    "event or your account. To have your name, phone number or other personal data taken out of a copy, report "
    "the copy from its page or write to us through the contact form. The site mails you about such copies only if "
    "you ask for it in your profile.",
    "The app will see your own entries in events with timing by tracks, take the nearest by itself and record your "
    "tracks for them. It gets no other power over your account. You can revoke its access in your profile, in the "
    "tracker phones section.",
]


# The same, said with a count (ngettext): its singular and plural
SENT_THERE_COUNTED = [
    (
        "Your saved filter has more than %(count)s place: the calendar opens on every place. Narrow it in your "
        "profile.",
        "Your saved filter has more than %(count)s places: the calendar opens on every place. Narrow it in your "
        "profile.",
    ),
]


@pytest.mark.parametrize("language", ["ru", "kk", "en"])
def test_a_hint_that_sends_a_member_to_the_profile_names_it_as_the_menu_does(language):
    with translation.override(language):
        name = pgettext(*PAGE).split()[-1].lower()
        said = [(hint, gettext(hint)) for hint in SENT_THERE]
        said += [
            (singular if n == 1 else plural, ngettext(singular, plural, n))
            for singular, plural in SENT_THERE_COUNTED
            for n in (1, 2, 5)
        ]
        for hint, text in said:
            assert text != hint or language == "en", f"no {language} translation: {hint}"
            assert name in text.lower(), f"{language}: {text}"


@pytest.mark.parametrize("language", ["ru", "kk"])
def test_a_package_s_own_profile_keeps_its_word(language):
    """Wagtail's admin has a "Profile" tab of its own, for an editor's account settings; the member's
    cabinet, its own string, renames none of it (Kazakh falls back to Wagtail's Russian, as before)."""
    with translation.override(language):
        assert gettext("Profile") not in ("Profile", pgettext(*PAGE))
