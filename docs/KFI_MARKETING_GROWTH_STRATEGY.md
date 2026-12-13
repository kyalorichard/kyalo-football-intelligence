# KFI Marketing and Growth Strategy

## Purpose

Build a measurable, consent-aware growth function inside the KFI administrator console. Marketing should acquire suitable users, activate them, convert free users to paid memberships, retain subscribers and create referral-led growth. Marketing campaigns and paid advert inventory remain separate: marketing campaigns promote KFI; advert campaigns sell placements to third-party advertisers.

## Growth funnel and KPIs

| Funnel stage | Tactics | Core measures |
|---|---|---|
| Awareness | Search engine optimisation, football analysis articles, social clips, creator partnerships | Reach, branded search, organic sessions, cost per visitor |
| Acquisition | Free account, free prediction previews, referral links, partner campaigns | Visitor-to-signup rate, cost per signup |
| Activation | Onboarding, preference selection, saved teams/leagues, first prediction interaction | First-session completion, activated users |
| Conversion | Sample premium analysis, plan comparison, time-limited introductory offers | Free-to-paid conversion, checkout completion, CAC |
| Retention | Matchday digests, useful alerts, renewal reminders, churn surveys | Renewal rate, churn, monthly recurring revenue |
| Referral | Member invite links, transparent reward rules, partner codes | Referral conversion, referred revenue, reward cost |

Never advertise a prediction as guaranteed, risk-free or certain. Marketing must explain that football predictions are probabilistic and betting involves financial risk. Do not target minors or encourage chasing losses.

## Recommended launch strategy

1. **Positioning:** market KFI as a football data and prediction intelligence platform. Lead with transparent performance records, methodology, fixture coverage and useful match analysis rather than claims of guaranteed wins.
2. **Free-to-paid funnel:** provide a limited free experience, demonstrate the quality of analysis, then clearly explain what paid tiers unlock. Show pricing and renewal terms before checkout.
3. **Content engine:** publish original match previews, league explainers, model methodology, historical performance reviews and responsible-use content. Every article should link to relevant fixtures and a clear signup path.
4. **Search and social:** build indexable league/team pages and evergreen explainers. Distribute short-form analysis on relevant social channels with trackable campaign links.
5. **Lifecycle messaging:** use onboarding, matchday engagement, subscription expiry and renewal communications. Marketing messages require recorded opt-in and a working unsubscribe preference; essential payment/security messages remain transactional.
6. **Referral programme:** issue unique member codes, track signup and qualifying paid conversion, and only award rewards after fraud and payment checks. Add clear terms and limits.
7. **Partnerships:** test football creators, fan communities, sports publishers and affiliate partners with unique campaign codes and disclosed commercial relationships.
8. **Paid acquisition:** begin with small, capped experiments. Check each advertising platform's current rules for gambling-adjacent or betting-prediction content and obtain any required approval before spending.

## Admin Marketing Centre

The proposed console should provide:

- Campaign planner: objective, channel, audience segment, budget, dates, landing page, draft/scheduled/active/paused/completed states.
- Audience management: free users, active subscribers, expired subscribers, new registrations and inactive users. Email/push audiences must be filtered by explicit consent.
- Campaign calendar and approvals: operations/marketing role prepares campaigns; super admin approves external paid spend and sensitive offers.
- Attribution: UTM/source tags and campaign event tracking from impression/click through signup, checkout, paid conversion and renewal.
- Performance dashboard: reach, clicks, CTR, signups, activation, paid conversions, revenue, spend, CAC, conversion rate and ROI/ROAS where spend data is available.
- Referral management: code issuance, redemption, qualifying payment, fraud review and reward ledger.
- Consent and suppression: preference centre, unsubscribe, consent timestamp/source and suppression list. Never add all users to marketing email automatically.
- Experiments: A/B test landing pages, calls to action and onboarding variants with a declared primary metric.

## Data and measurement definitions

- Signup conversion = attributed new registrations / attributed landing sessions.
- Paid conversion = attributed first paid customers / attributed signups.
- CAC = campaign spend / attributed new paying customers.
- ROAS = attributed paid revenue / campaign spend. Report attribution window and avoid presenting it as profit.
- Retention = subscribers still active at the end of a cohort period / subscribers at cohort start.
- Referral conversion = referred users with qualifying paid order / valid referred signups.

Use a documented attribution model (initially last non-direct click with a 30-day window), retain first-touch source where possible, and make the window configurable. Separate gross payments, refunds, provider fees and marketing spend when reporting profitability.

## Implementation and safeguards

Migration `007_marketing_growth.sql` creates campaign, event, consent-preference and referral foundations. It does not automatically send campaigns, create discounts, issue rewards or activate paid media. These require subsequent API/UI work, role permissions, provider configuration and end-to-end tests.

Before launch:
- Review local privacy, consumer protection, advertising and applicable gambling-related rules in every target market.
- Check the current platform advertising policies for prediction/betting-adjacent services.
- Obtain explicit, auditable consent for marketing email and push notifications; provide unsubscribe and preference controls.
- Use rate limits, suppression lists, deduplication and approval for bulk sends.
- Prevent self-referrals, duplicate accounts and rewards on reversed/refunded transactions.
- Do not expose customer lists or campaign data to third-party advertisers.
- Never claim guaranteed betting outcomes or use fabricated win-rate/performance claims.


## Implementation status

The current implementation now includes an administrator campaign planner and register, explicit email publishing, member-managed channel preferences, immutable consent-change history, consent revalidation immediately before delivery, hashed single-use unsubscribe tokens, and Resend outbox delivery. Referral codes are generated per member, accepted at checkout, and qualified only after verified payment; failed checkouts and later payment reversals/refunds do not count as successful referrals. The administrator workspace includes referral reporting.

The current release sends marketing email only. Future-dated scheduling, A/B testing, open/click tracking instrumentation, push/social/in-app delivery integrations, and automatic referral reward fulfilment remain future work. Referral rewards default to `none`; no discount, credit or membership extension is automatically granted. Apply database migrations 008 and 009 after migration 007 before enabling these endpoints and workers.
