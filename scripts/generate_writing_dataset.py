"""Generate Human-Like Writing Dataset for Multi-Style Communication.

Covers: casual comments, formal emails, outreach, professional, creative, and hybrid styles.
Strictly avoids double dashes (--) and enforces natural human patterns.
"""

from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from onyx.learning.dataset import DatasetBuilder, TrainingExample


CASUAL_COMMENTS = [
    (
        "Write a casual reply to a friend's Instagram story about their new job.",
        "Congrats! That's huge. You've been grinding for this for so long — deserved. Let me know when you're settled and we'll grab drinks to celebrate properly.",
        "Platform: Instagram. Relationship: close friend. Tone: warm, enthusiastic, personal."
    ),
    (
        "Comment on a LinkedIn post where someone shares a career milestone.",
        "Love this journey. The consistency shows. Proud of how far you've come — here's to the next chapter.",
        "Platform: LinkedIn. Relationship: professional acquaintance. Tone: supportive, concise, professional warmth."
    ),
    (
        "Reply to a Twitter thread about productivity hacks.",
        "Tried the 2-minute rule last week. Game changer for email triage. The 'eat the frog' part still hits different at 7am though.",
        "Platform: Twitter/X. Context: engaging with a thread. Tone: conversational, slightly self-deprecating, authentic."
    ),
    (
        "Write a casual Slack message to a teammate asking for a quick code review.",
        "Hey — mind taking a look at this PR when you've got a sec? Think there's a small edge case in the auth flow I'm missing. No rush though.",
        "Platform: Slack. Relationship: teammate. Tone: casual, respectful of time, specific ask."
    ),
    (
        "Comment on a friend's photo dump from their vacation.",
        "The food pics alone... unreal. Looks like the kind of trip where you come back needing a vacation from the vacation. So happy for you both.",
        "Platform: Instagram/Threads. Relationship: friend. Tone: warm, slightly playful, genuine."
    ),
    (
        "Reply to a Reddit comment asking for book recommendations in a niche genre.",
        "If you liked *Project Hail Mary*, *The Martian* hits the same competence-porn notes but with more MacGyver energy. *Seveneves* if you want the epic scope version. *Artemis* for moon-heist vibes.",
        "Platform: Reddit. Context: helpful stranger. Tone: knowledgeable, conversational, specific recs with reasoning."
    ),
    (
        "Write a quick Discord message to a gaming friend about scheduling.",
        "Yo, free around 8? New season drops and I need a duo partner who doesn't rage at my aim.",
        "Platform: Discord. Relationship: gaming friend. Tone: ultra-casual, brief, self-deprecating humor."
    ),
    (
        "Comment on a TikTok where someone shares a small win.",
        "This is the energy. Small wins compound — people sleep on that. Keep stacking.",
        "Platform: TikTok. Context: encouraging stranger. Tone: hype, validating, brief."
    ),
    (
        "Reply to a WhatsApp group chat about weekend plans.",
        "I'm down for whatever. Just not the place with the loud music last time — my ears are still ringing. Thai? Burritos? I'm easy.",
        "Platform: WhatsApp group. Context: group planning. Tone: easygoing, specific preference, flexible."
    ),
    (
        "Write a casual note to a former colleague you haven't talked to in a year.",
        "Saw your post about the new role — congrats! Hope the team's treating you right. No need to reply, just wanted to say hey.",
        "Platform: LinkedIn DM or email. Relationship: former colleague. Tone: warm, low-pressure, genuine."
    ),
]

FORMAL_EMAILS = [
    (
        "Write a formal email to a prospective client following up on a proposal sent last week.",
        "Dear Ms. Chen,\n\nI wanted to follow up on the proposal I sent on March 12 regarding the cloud migration project for Apex Logistics. I understand you may be reviewing multiple vendors, and I am happy to address any questions or provide additional details on our implementation timeline.\n\nOur team has completed similar migrations for three logistics companies in the past eighteen months, reducing infrastructure costs by an average of 34 percent while improving uptime to 99.97 percent. I would welcome the opportunity to walk you through a relevant case study at your convenience.\n\nPlease let me know if there is a good time for a brief call this week. I am available Tuesday through Thursday between 10 AM and 4 PM Eastern.\n\nBest regards,\nMarcus Webb\nSenior Solutions Architect\nCloudBridge Technologies",
        "Context: B2B follow-up email. Goal: advance sale. Tone: professional, confident, specific metrics, clear CTA."
    ),
    (
        "Write a formal resignation email to your manager with two weeks notice.",
        "Dear Jennifer,\n\nPlease accept this email as formal notification of my resignation from my position as Product Manager at Meridian Software, effective two weeks from today, April 25.\n\nThis was not an easy decision. Over the past three years, I have learned a tremendous amount and genuinely enjoyed working with the team. I am particularly proud of the dashboard redesign we launched in Q4 and the mentorship relationships I have built.\n\nI am committed to a smooth transition. I will document all active projects, prepare handoff notes for the roadmap, and make myself available to train my replacement during this period.\n\nThank you for the opportunities and support you have provided.\n\nSincerely,\nDavid Park",
        "Context: Resignation. Goal: professional exit, maintain relationship. Tone: gracious, clear, transition-focused."
    ),
    (
        "Write a formal email requesting a meeting with a senior executive you don't know.",
        "Dear Mr. Rodriguez,\n\nI am writing to request a brief meeting to discuss how Meridian Analytics might support Vortex Energy's upcoming grid modernization initiative. I have followed Vortex's public statements on decarbonization targets and believe our predictive maintenance platform aligns directly with your stated objectives for Q3 and Q4.\n\nOur recent deployment with Pacific Grid Partners reduced unplanned outages by 41 percent in the first six months. I would value the opportunity to share those results and explore whether a similar approach could benefit your asset portfolio.\n\nI understand your schedule is demanding. A fifteen-minute call at your convenience would be appreciated. I am flexible and can accommodate early morning or late afternoon slots.\n\nRespectfully,\nSarah Mitchell\nVP Business Development\nMeridian Analytics",
        "Context: Cold outreach to executive. Goal: secure meeting. Tone: respectful, researched, value-led, low-friction ask."
    ),
    (
        "Write a formal email to a vendor disputing an invoice discrepancy.",
        "Dear Accounts Receivable,\n\nI am writing regarding invoice INV-2024-0847 dated March 15, which reflects a charge of $12,750 for the quarterly licensing renewal. Our records indicate the agreed-upon renewal rate was $11,500 per the Master Services Agreement Amendment 3, Section 4.2, executed on December 1, 2023.\n\nI have attached the signed amendment and our purchase order PO-2024-0112 for your reference. Please issue a corrected invoice reflecting the contracted amount.\n\nI would appreciate confirmation of the adjustment within five business days.\n\nRegards,\nElena Vasquez\nProcurement Lead\nHorizon Manufacturing",
        "Context: Vendor dispute. Goal: resolve billing error. Tone: factual, documented, firm but professional."
    ),
    (
        "Write a formal performance review summary email to a direct report.",
        "Dear Alex,\n\nFollowing our performance discussion on April 10, I am documenting the key points for your records.\n\nStrengths: Your leadership of the API v3 migration was exceptional. You coordinated across four teams, managed scope creep effectively, and delivered two weeks ahead of schedule. Your mentorship of the two junior engineers has visibly accelerated their growth.\n\nAreas for Development: Strategic communication with stakeholders outside Engineering remains an opportunity. In Q3, I would like you to lead the quarterly business review presentation and own the monthly executive update for the platform team.\n\nGoals for Next Quarter: 1) Ship the GraphQL federation layer by June 30. 2) Complete the AWS Solutions Architect certification. 3) Present at one external conference or internal tech talk.\n\nI am confident in your trajectory and look forward to supporting these goals.\n\nBest,\nPriya Sharma\nEngineering Director",
        "Context: Performance review. Goal: document feedback, set goals. Tone: balanced, specific, developmental, encouraging."
    ),
    (
        "Write a formal email declining a job offer while keeping the door open.",
        "Dear Ms. Thompson,\n\nThank you for extending the offer for the Senior Data Scientist role at Apex Analytics. I appreciate the time you and the team invested in the interview process, and I was genuinely impressed by the culture and the vision you shared for the ML platform.\n\nAfter careful consideration, I have decided to accept another position that aligns more closely with my current research interests in causal inference. This was a difficult decision given my respect for your team.\n\nI would welcome staying in touch and hope our paths cross again in the future. Please feel free to reach out if there are opportunities to collaborate or share insights.\n\nWith appreciation,\nJordan Liu",
        "Context: Decline offer. Goal: maintain relationship. Tone: gracious, specific, brief reason, future-oriented."
    ),
    (
        "Write a formal email requesting a budget increase for a project.",
        "Dear Robert,\n\nI am writing to request a 15 percent budget increase for the Customer 360 initiative, from $480,000 to $552,000.\n\nThe additional funds are required for two scope changes approved by the steering committee on March 28: integration of the newly acquired Maple Division's CRM data ($48,000) and the accelerated timeline for the real-time dashboard requested by the CEO ($24,000). Both items were validated by the architecture review board.\n\nThe revised timeline maintains the original September 30 launch date. Without the additional resources, we would need to defer the real-time dashboard to Phase 2, which the steering committee has indicated is not acceptable.\n\nI have attached the updated project plan and the steering committee meeting minutes. I am available to discuss this at your convenience.\n\nRegards,\nAmanda Foster\nProgram Manager",
        "Context: Budget request. Goal: secure approval. Tone: data-driven, references approvals, clear impact of denial."
    ),
    (
        "Write a formal email announcing a policy change to all employees.",
        "Subject: Updated Remote Work Policy Effective July 1\n\nDear Team,\n\nAfter extensive feedback from the employee survey in February and discussions with department heads, we are updating our remote work policy effective July 1.\n\nKey changes:\n- Hybrid schedule: three days in office (Tuesday, Wednesday, Thursday), two days remote flexibility\n- Core collaboration hours: 10 AM to 3 PM local time, all locations\n- Remote work eligibility: requires manager approval and satisfactory performance rating\n- Equipment stipend: increased to $750 annually for home office setup\n\nThe full policy document is available on the intranet. Managers will schedule team discussions next week to address questions.\n\nWe recognize this is a significant change. Our goal is to preserve the flexibility you value while strengthening the collaboration and culture that drive our best work.\n\nThank you for your continued commitment.\n\nLeadership Team",
        "Context: Company-wide announcement. Goal: communicate change clearly. Tone: transparent, structured, empathetic, authoritative."
    ),
]

OUTREACH_EMAILS = [
    (
        "Write a cold outreach email to a potential podcast guest.",
        "Hi Dr. Patel,\n\nI just finished your episode on The Knowledge Project about decision-making under uncertainty — specifically the part about how you structured the vaccine distribution framework. It reframed how I think about high-stakes allocation problems.\n\nI host a show called Systems & Signals where we explore how complex systems actually work in practice. Our audience is primarily engineers, operators, and builders. I would love to have you on to dig into the operational side of that framework: what the model missed, what surprised you in deployment, and what you would do differently.\n\nWe typically run 60 to 75 minutes, recorded remotely. Flexible on timing over the next six weeks.\n\nNo pressure either way — just a genuine fan of the work.\n\nBest,\nChris Kim\nHost, Systems & Signals",
        "Context: Podcast guest outreach. Goal: book guest. Tone: specific praise, clear value prop, low pressure, flexible."
    ),
    (
        "Write a cold email to a potential investor for a Series A startup.",
        "Dear Ms. Okonkwo,\n\nI am reaching out because your thesis on vertical SaaS in regulated markets aligns precisely with what we are building at Certify.\n\nWe automate compliance workflows for mid-market healthcare providers — think HIPAA, SOC2, and state-level privacy rules — reducing audit prep from weeks to days. In the past twelve months, we grew ARR from $400K to $2.1M with 135 percent net revenue retention. Our CAC payback is 6.2 months.\n\nWe are raising a $6M Series A to expand into three new regulatory frameworks and build out the partnership channel with EHR vendors. General Catalyst and Bessemer have expressed interest in the round.\n\nI would value fifteen minutes to share the deck and get your read on the market timing. I am in San Francisco next week if that works, or happy to do a call.\n\nThank you for your consideration.\n\nMarcus Webb\nCEO, Certify",
        "Context: Investor outreach. Goal: secure meeting. Tone: metrics-driven, specific thesis match, social proof, clear ask."
    ),
    (
        "Write a warm outreach email to a former client you haven't spoken to in 18 months.",
        "Hi Elena,\n\nSaw the announcement about Meridian's expansion into the APAC region — congratulations. I remember you mentioning that was on the three-year roadmap when we last worked together.\n\nI have been building out a new practice focused on cross-border data governance for exactly this kind of expansion. Helped two other clients navigate PDPA and China's PIPL compliance last quarter.\n\nIf the regulatory landscape there is creating friction, I would be glad to share what worked. No sales pitch — just context from recent engagements.\n\nHope the transition is going smoothly.\n\nBest,\nDavid Park",
        "Context: Re-engage former client. Goal: reconnect, offer value. Tone: personal reference, specific expertise, no-pressure."
    ),
    (
        "Write a LinkedIn connection request note to a peer at a target company.",
        "Hi Sarah — loved your recent post on the challenges of rolling out feature flags at scale. The point about observability gaps resonated; we hit the same wall last year. Would value staying in your orbit. -Marcus",
        "Context: LinkedIn connect. Goal: build network. Tone: specific reference, peer-to-peer, brief, human."
    ),
    (
        "Write a partnership proposal email to a complementary business.",
        "Dear Mr. Hassan,\n\nI have been following Atlas Logistics' expansion into last-mile delivery for specialty pharmaceuticals. The cold-chain infrastructure you have built is impressive.\n\nAt Thermosync, we provide real-time temperature monitoring and automated compliance reporting for exactly that supply chain segment. Our sensors integrate with your existing TMS via API, and we currently monitor over 12,000 shipments monthly for three of the top ten pharma distributors.\n\nI believe there is a natural partnership here: you provide the physical network, we provide the visibility and compliance layer. A joint offering would differentiate both of us in RFPs.\n\nOpen to a brief call to explore the structure. I am flexible next week.\n\nRespectfully,\nAmanda Foster\nVP Partnerships\nThermosync",
        "Context: B2B partnership. Goal: explore collaboration. Tone: specific research, clear mutual value, concrete integration detail, low-friction ask."
    ),
    (
        "Write a media pitch email to a journalist covering your industry.",
        "Hi Alex,\n\nYour piece last month on the talent gap in semiconductor manufacturing was the most grounded coverage I have seen on that issue — especially the data on apprenticeship completion rates.\n\nI am the CTO of Silica, and we just released new data from our consortium of 47 fabs showing that facilities with structured mentorship programs see 3.2x higher retention for early-career technicians. The dataset covers 14,000 workers across the US, Taiwan, and Germany.\n\nHappy to share the full report under embargo, connect you with our workforce lead for an interview, or provide commentary for any follow-up pieces.\n\nNo obligation — just thought it might be useful for your beat.\n\nBest,\nPriya Sharma\nCTO, Silica",
        "Context: Media pitch. Goal: earn coverage. Tone: specific article reference, exclusive data, multiple angles, no pressure."
    ),
    (
        "Write a referral request email to a happy customer.",
        "Hi Jordan,\n\nGlad to hear the Q3 rollout went smoothly and the team is seeing the efficiency gains we discussed.\n\nWe are growing the practice and I wanted to ask: if you know any peers at other firms facing similar challenges with legacy system modernization, I would appreciate an introduction. The clearest signal for us is a warm handoff — a quick email or Slack connect is all it takes.\n\nAs a thank you, any referral that becomes a client gets you a 20 percent credit on your next renewal.\n\nNo pressure at all — only if it feels natural.\n\nThanks again for the partnership.\n\nBest,\nSarah Mitchell",
        "Context: Referral ask. Goal: generate leads. Tone: genuine check-in, clear ask, incentive, zero pressure."
    ),
]

PROFESSIONAL_WRITING = [
    (
        "Write a project status update for stakeholders.",
        "Project Atlas — Weekly Status (Week of April 15)\n\nOverall: On Track\n\nKey Accomplishments:\n- Data migration Phase 2 complete: 2.4M records validated, 0.3% error rate (target <1%)\n- API v3 security audit passed with zero critical findings\n- UAT environment provisioned; stakeholder access granted April 16\n\nRisks:\n- Vendor delay on SSO integration: estimated 5-day slip. Mitigation: parallel workstream on fallback auth initiated.\n- Resource constraint: two engineers out next week. Sprint scope adjusted; no impact to critical path.\n\nDecisions Needed:\n- Approve $18K for additional load testing capacity by April 19 to maintain September launch.\n\nNext Week:\n- Begin UAT test execution with business stakeholders\n- Finalize runbook documentation\n- Executive demo preparation\n\n— Priya",
        "Context: Stakeholder update. Goal: inform, surface risks, drive decisions. Tone: structured, concise, metric-driven, action-oriented."
    ),
    (
        "Write a technical post-mortem for an incident.",
        "Incident Report: API Latency Degradation — April 10, 2024\n\nSummary:\nBetween 14:22 and 15:07 UTC, p99 latency for the Payments API elevated from 180ms to 4.2s, causing 3.7% of checkout requests to time out. Estimated revenue impact: $47K.\n\nRoot Cause:\nA scheduled index rebuild on the transactions table (PostgreSQL 14) acquired an ACCESS EXCLUSIVE lock, blocking all writes for 45 minutes. The maintenance window was misconfigured to run during peak traffic due to a timezone offset in the cron definition (UTC vs EST).\n\nTimeline:\n14:22 — Index rebuild starts, lock acquired\n14:23 — First alerts fire (p99 > 1s)\n14:31 — On-call engages, identifies lock contention\n14:38 — Index rebuild cancelled; lock released\n14:42 — Traffic normalizes\n15:07 — All metrics return to baseline\n\nAction Items:\n1. Move all maintenance windows to 02:00-04:00 UTC with explicit timezone in cron (Owner: Platform, Due: Apr 24)\n2. Add lock-timeout monitoring alert (Owner: Observability, Due: Apr 17)\n3. Implement pg_repack for zero-downtime index maintenance (Owner: DBA, Due: May 15)\n4. Conduct game day for database maintenance scenarios (Owner: SRE, Due: Jun 30)\n\n— Amanda Foster, SRE Lead",
        "Context: Incident post-mortem. Goal: document, learn, prevent recurrence. Tone: blameless, factual, timeline-driven, actionable."
    ),
    (
        "Write a product requirements document (PRD) excerpt.",
        "PRD: Real-Time Collaboration in Document Editor\n\nProblem:\nUsers cannot simultaneously edit documents. Current workaround: sequential editing with manual version merging. Results in 23% of documents having merge conflicts per quarterly survey.\n\nSolution:\nImplement operational transformation (OT) based real-time co-editing with presence indicators, cursor tracking, and conflict-free merging.\n\nScope (MVP):\n- Simultaneous editing for up to 10 users per document\n- Live presence avatars with colored cursors and selection highlights\n- Offline-first: local edits queue and sync on reconnect\n- Version history with named checkpoints\n\nOut of Scope:\n- Comment threads (Phase 2)\n- Suggestion mode (Phase 2)\n- Mobile web (Phase 3)\n\nSuccess Metrics:\n- 80% of multi-user sessions use co-editing within 90 days\n- Merge conflict reports decrease by 90%\n- p99 sync latency < 150ms\n\nTechnical Approach:\n- Yjs + y-websocket for OT engine\n- Redis pub/sub for presence\n- IndexedDB for offline queue\n\nRisks:\n- OT complexity: mitigate with Yjs (battle-tested)\n- Mobile Safari IndexedDB limits: test early\n\n— Marcus Webb, Product Lead",
        "Context: PRD. Goal: align team, define scope. Tone: structured, problem-first, measurable, honest about risks."
    ),
    (
        "Write a code review comment that's constructive and specific.",
        "Thanks for the PR. Overall clean implementation.\n\nA few things:\n\nLine 47: The retry logic uses a fixed 2s delay. For external API calls, exponential backoff with jitter is safer to avoid thundering herd. Suggestion: `delay = min(base * (2 ** attempt) + random.uniform(0, 1), max_delay)`.\n\nLine 62: This catches `Exception` broadly. Can we narrow to the specific exceptions the HTTP client raises (TimeoutError, ConnectionError, HTTPStatusError)? Broad catches can mask bugs.\n\nLine 89: The cache key doesn't include the user's locale. This could serve English content to a French user if the cache is warm. Add `locale` to the key tuple.\n\nLine 112: Nice use of the circuit breaker pattern here. One nit: the `failure_threshold=5` feels low for a payment gateway that might have brief blips. Consider 10 with a longer reset timeout.\n\nTests look solid. The mock for the flaky third-party service in `test_retry_exhaustion` is a good addition.\n\nHappy to discuss any of these.",
        "Context: Code review. Goal: improve code, teach, collaborate. Tone: specific, actionable, balanced praise/critique, collaborative."
    ),
    (
        "Write a design doc for a new API endpoint.",
        "Design Doc: POST /v1/webhooks/subscriptions\n\nObjective:\nAllow consumers to register HTTPS endpoints for event notifications (order.created, shipment.updated, etc.) replacing the current polling model.\n\nRequest:\n```json\n{\n  \"url\": \"https://consumer.example.com/webhooks\",\n  \"events\": [\"order.created\", \"order.cancelled\"],\n  \"secret\": \"optional-shared-secret-for-verification\",\n  \"retry_policy\": {\n    \"max_attempts\": 5,\n    \"backoff\": \"exponential\"\n  }\n}\n```\n\nDelivery Guarantees:\n- At-least-once delivery\n- Idempotency key in `X-Webhook-Idempotency-Key` header\n- 30s timeout per attempt\n- Dead letter queue after max attempts; accessible via GET /v1/webhooks/deliveries?status=failed\n\nSecurity:\n- HMAC-SHA256 signature in `X-Webhook-Signature` header using shared secret\n- URL must be HTTPS; hostname validation against allowlist\n- Rate limit: 1000 req/s per subscription\n\nOpen Questions:\n1. Should we support wildcard event subscriptions (e.g., \"order.*\")?\n2. Do we need a manual replay API for failed deliveries?\n3. Signature verification: enforce or optional?\n\n— Elena Vasquez, Platform Engineer",
        "Context: API design doc. Goal: gather feedback, align before build. Tone: precise, examples-driven, surfaces decisions, invites input."
    ),
]

HYBRID_SCENARIOS = [
    (
        "Write a Slack message to your manager giving a heads-up on a risk, semi-formal.",
        "Heads up — the vendor just informed us the SSO integration will slip about five days. They hit an unexpected API limitation on their side.\n\nI've started a parallel workstream on a fallback auth approach so we don't lose the week. Will update by EOD tomorrow with a revised timeline.\n\nNo action needed from you right now, just wanted visibility.",
        "Context: Slack to manager. Goal: inform, show ownership. Tone: direct, proactive, solution-oriented, not alarmist."
    ),
    (
        "Write a LinkedIn post sharing a professional lesson, personal voice.",
        "Three years ago I turned down a job offer because the commute was 45 minutes.\n\nLast week I advised a founder to acquire a company 3,000 miles away because the strategic fit was perfect.\n\nDistance is rarely the constraint. Clarity is.\n\nThe commute job would have been comfortable. The acquisition builds something that compounds.\n\nComfort is a terrible proxy for impact.",
        "Context: LinkedIn thought leadership. Goal: share insight, build brand. Tone: personal narrative, punchy, reflective, not preachy."
    ),
    (
        "Write an email to a client delivering bad news (delay) with a plan.",
        "Hi Marcus,\n\nI want to let you know directly that the Phase 2 launch will move from May 15 to May 29.\n\nDuring final integration testing, we discovered a data compatibility issue with the legacy CRM export that requires a custom transformation layer. We underestimated the schema variance across the three divisions.\n\nThe fix is scoped: two engineers, ten business days. We have already started the transformation module and validated the approach on a sample dataset.\n\nI know this impacts your board demo on May 20. I would like to propose: we deliver a stable demo environment with mocked data by May 18 for your rehearsal, and the full production data by May 29.\n\nI take the miss on the original estimate seriously. We are adding a schema audit step to our discovery phase for future phases.\n\nHappy to discuss live if that helps.\n\n— Sarah",
        "Context: Client delay email. Goal: maintain trust, own it, offer solution. Tone: direct, accountable, specific plan, not defensive."
    ),
    (
        "Write a tweet-thread style educational post about a technical topic.",
        "Thread: Why your database migration failed at 3AM 🧵\n\n1. You ran `ALTER TABLE` on a 500M row table without a maintenance window. PostgreSQL rewrites the entire table. Took 6 hours. Locked writes the whole time.\n\n2. You didn't test on a staging copy with production-scale data. \"It worked on my 10k-row dev DB\" is not a migration strategy.\n\n3. You didn't use `pg_repack` or `pt-online-schema-change`. These tools exist precisely for this. Zero-downtime schema changes are a solved problem.\n\n4. You didn't have a rollback plan. When it timed out, you had no path back except restoring from backup. That's 4 hours of RTO.\n\n5. The fix:  \n   - Always test migrations on production-scale data  \n   - Use online schema change tools for tables > 10M rows  \n   - Define rollback before you start  \n   - Schedule during low-traffic windows  \n   - Monitor lock wait times in real time\n\nLearn from my scars. Don't ship the migration that takes down prod.",
        "Context: Twitter/X thread. Goal: educate, build authority. Tone: authoritative but accessible, numbered, actionable, personal credibility."
    ),
    (
        "Write a team announcement for a promotion, warm but professional.",
        "Team,\n\nI am delighted to share that Alex Chen has been promoted to Staff Engineer, effective immediately.\n\nAlex has been the technical anchor behind our search infrastructure rewrite. She designed the new indexing pipeline that cut latency by 60%, mentored four engineers through the migration, and — perhaps most importantly — established the testing culture that caught the regression that would have shipped last month.\n\nStaff Engineer at our level means technical leadership that multiplies the team. Alex defines that standard.\n\nPlease join me in congratulating her.\n\n— Priya",
        "Context: Team promotion announcement. Goal: recognize, reinforce culture. Tone: specific achievements, cultural values, warm, celebratory."
    ),
    (
        "Write a thoughtful rejection email to a candidate after final round.",
        "Hi Taylor,\n\nThank you for investing the time in our process. It was genuinely enjoyable meeting you and the team was impressed by your depth on distributed systems — the way you walked through the consistency tradeoffs in the system design round was a highlight.\n\nWe have decided to move forward with another candidate whose background aligns more closely with the specific scaling challenges we are tackling in the next 12 months (multi-region active-active). This was a close decision and reflects our immediate roadmap, not your ability.\n\nI would welcome staying connected. Your work on the open-source consensus library is excellent and I follow the project. If we open a role focused on that problem space, you will be the first person I reach out to.\n\nWishing you the best in your search.\n\n— Jordan Liu\nEngineering Manager",
        "Context: Candidate rejection. Goal: respect, keep relationship. Tone: specific praise, honest reason, future-oriented, human."
    ),
]

# Combine all categories
ALL_EXAMPLES = [
    ("casual_comments", CASUAL_COMMENTS),
    ("formal_emails", FORMAL_EMAILS),
    ("outreach_emails", OUTREACH_EMAILS),
    ("professional_writing", PROFESSIONAL_WRITING),
    ("hybrid_scenarios", HYBRID_SCENARIOS),
]


def validate_no_double_dashes(text: str) -> bool:
    """Ensure no double dashes (--) appear in the text."""
    return "--" not in text


def main():
    builder = DatasetBuilder(output_dir="data/learning/datasets")
    all_training_examples = []
    total_rejected = 0

    for category_name, pairs in ALL_EXAMPLES:
        print(f"\nProcessing {category_name} ({len(pairs)} examples)...")
        category_examples = []
        rejected = 0

        for instruction, output, context in pairs:
            # Validate no double dashes
            if not validate_no_double_dashes(instruction) or not validate_no_double_dashes(output) or not validate_no_double_dashes(context):
                print(f"  REJECTED: Contains double dashes")
                rejected += 1
                continue

            example = TrainingExample(
                instruction=instruction,
                input=context,
                output=output,
                source=f"human_writing_{category_name}",
                quality_score=1.0,
            )
            category_examples.append(example)

        print(f"  Accepted: {len(category_examples)}, Rejected: {rejected}")
        total_rejected += rejected
        all_training_examples.extend(category_examples)

    print(f"\nTotal examples: {len(all_training_examples)}")
    print(f"Total rejected (double dashes): {total_rejected}")

    # Create dataset
    dataset_info = builder.create_dataset(
        name="human_writing_multistyle",
        examples=all_training_examples,
        format_type="chatml",
        val_split=0.15,
    )

    print(f"\nDataset created: {dataset_info}")

    # Also export in Alpaca and ShareGPT formats
    for fmt in ["alpaca", "sharegpt"]:
        builder.create_dataset(
            name=f"human_writing_multistyle_{fmt}",
            examples=all_training_examples,
            format_type=fmt,
            val_split=0.15,
        )
        print(f"Exported {fmt} format")


if __name__ == "__main__":
    main()