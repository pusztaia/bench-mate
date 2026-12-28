"""The AI routes: Explain this shot, the coach, the profile suggestion, the coffee advice and the settings test. (split out of server.py in 1.5.22).

A mixin of the request handler: its methods are routed from the tables at the end of server.py, by name."""
from __future__ import annotations

import coffee_advice
import gemini_client
import grind_start
import profile_suggest
import shot_coach
import shot_explain
import shot_notes
from common import NotFound
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


class AiRoutes:
    def get_ai(self, _):
        # Settings -> AI: every AI service in order, on/off, whether its key file is there, model, OmniRoute's address
        return gemini_client.overview()

    def get_explain_status(self, _):
        # whether Explain this shot can be asked (a Gemini key is set) and with which model; never the key
        return shot_explain.status()

    def get_shot_explanation(self, rest):
        """The explanation kept for a shot (data/explanations/<id>.json); ?ts= its timestamp (ids are reused)."""
        raw_id = Path(unquote(rest)).name
        if not raw_id.isdigit():
            raise ValueError('invalid shot id')
        rec = shot_explain.load(self.server.explain_dir, int(raw_id), (parse_qs(urlparse(self.path).query).get('ts') or [''])[0])
        if rec is None:
            raise NotFound('no explanation kept for this shot')
        return rec

    def get_profile_suggest_prompt(self, _):
        """What the AI is told before the coffee's summary (the generator's prompt button shows it with the summary it would send)."""
        return {'instruction': profile_suggest.prompt_instruction()}

    def get_profile_suggestion(self, rest):
        """The profile suggestion kept for a coffee (data/profile-suggestions/<bean_id>.json)."""
        rec = profile_suggest.load(self.server.suggest_dir, unquote(rest).split('?')[0])
        if rec is None:
            raise NotFound('no suggestion kept for this coffee')
        return rec

    def get_grind_start(self, _):
        """The AI's first grinder settings kept so far (data/grind-starts.json)."""
        return {'answers': grind_start.kept(self.server.data_dir)}

    def get_coffee_advice(self, _):
        """The roaster list and the last kept advice (data/coffee-advice/)."""
        return {'roasters': coffee_advice.load_roasters(self.server.advice_dir), 'last': coffee_advice.load_last(self.server.advice_dir)}

    def get_coach_kept(self, _rest):
        """The coach's answers kept so far, one line each (the Insights page before a coffee is picked)."""
        return {'answers': shot_coach.kept(self.server.coach_dir)}

    def get_coach(self, rest):
        """The AI coach's answer kept for a coffee (data/coaching/<bean_id>-<mode>.json); ?mode=dial_in|review."""
        mode = (parse_qs(urlparse(self.path).query).get('mode') or [''])[0]
        rec = shot_coach.load(self.server.coach_dir, unquote(rest).split('?')[0], mode)
        if rec is None:
            raise NotFound('no answer kept for this coffee')
        return rec

    def post_ai_test(self, body):
        # Settings -> AI -> Test (on request): one small request to that service only; nothing else is sent
        return gemini_client.test(body.get('provider'))

    def post_shot_explain(self, body):
        # Explain this shot (Shot viewer, on request): the page's summary of one shot to Google Gemini, the answer kept
        # here. Nothing reaches the GaggiMate.
        sid = shot_notes.shot_id(body.get('shot_id'))
        return shot_explain.explain_shot(self.server.explain_dir, sid, body.get('shot_ts') or '', gemini_client.strip_private(body.get('context')), body.get('context_key') or '')

    def post_shot_explain_followup(self, body):
        # a follow-up question about an explained shot (Shot viewer, on request): the page's summary, the kept explanation,
        # the conversation so far and the question to the AI of Settings -> AI; the pair kept here. Nothing reaches the GaggiMate.
        sid = shot_notes.shot_id(body.get('shot_id'))
        return shot_explain.ask_followup(self.server.explain_dir, sid, body.get('shot_ts') or '',
                                         gemini_client.strip_private(body.get('context')), body.get('question'))

    def post_coach(self, body):
        # AI coach (Shots -> Insights, on request): the page's summary of one coffee's shots to Google Gemini, the
        # answer kept here. Nothing reaches the GaggiMate.
        return shot_coach.coach(self.server.coach_dir, self.server.beans_dir, str(body.get('bean_id') or ''),
                                body.get('mode'), gemini_client.strip_private(body.get('context')), body.get('context_key') or '')

    def post_profile_suggest(self, body):
        # Profile suggestion (Profiles generator, on request): the page's summary of one coffee and the generator's
        # settings to Google Gemini, the answer kept here. Nothing reaches the GaggiMate.
        return profile_suggest.suggest(self.server.suggest_dir, self.server.beans_dir, str(body.get('bean_id') or ''),
                                       gemini_client.strip_private(body.get('context')), body.get('context_key') or '')

    def post_profile_suggest_followup(self, body):
        # a follow-up question about the kept suggestion: the same summary, the suggestion, the conversation and the question
        return profile_suggest.ask_followup(self.server.suggest_dir, self.server.beans_dir, str(body.get('bean_id') or ''),
                                            gemini_client.strip_private(body.get('context')), body.get('question'), body.get('context_key') or '')

    def post_grind_start(self, body):
        # Where to set the grinder (Profiles, on request): a coffee, the profile, the gear and the other coffees'
        # last settings to the AI of Settings -> AI; the checked answer is kept here. Nothing reaches the GaggiMate.
        return grind_start.ask(self.server.data_dir, self.server.beans_dir, body, gemini_client.strip_private(body.get('context')))

    def post_coffee_advice_roasters(self, body):
        return {'roasters': coffee_advice.save_roasters(self.server.advice_dir, body.get('roasters'))}

    def post_coffee_advice(self, body):
        # Coffee advice (Inventory -> Beans, on request): the ratings and properties of the coffees and the typed roasters to the
        # AI of Settings -> AI; the checked answer is kept here. Nothing reaches the GaggiMate.
        return coffee_advice.advise(self.server.advice_dir, self.server.beans_dir)
