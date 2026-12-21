# Ghana workplace and music accessibility targets

Research checked December 2026. A documented deployment is evidence of a target,
not proof that an exact version, employee role, company-specific interface or
every workflow is accessible. No proprietary workplace was accessed. Employer
authorization and synthetic/non-production data are required for acceptance testing.

## Documented Ghana banking platforms

| Institution | Documented product | Evidence |
|---|---|---|
| Consolidated Bank Ghana | Temenos Core Banking | [Temenos case study](https://www.temenos.com/success-story/consolidated-bank-ghana-success-story/) |
| ARB Apex Bank and member rural banks | Temenos Inclusive Banking | [Temenos case study](https://www.temenos.com/success-story/arb-apex-bank-success-story/) |
| First National Bank Ghana | Temenos Transact | [Inlaks announcement](https://ghana.inlaks.com/inlaks-successfully-implements-the-temenos-core-banking-application-for-first-national-bank-ghana/) |
| National Investment Bank | Temenos T24 Transact | [Inlaks announcement](https://www.inlaks.com/inlaks-temenos-enhance-digital-growth-for-national-investment-bank-of-ghana-with-t24-transact/) |
| FirstBank Ghana (then FBNBank) | Infosys Finacle | [Bank announcement](https://firstbankgroup.com/gh/2024/02/12/fbnbank-adopts-modern-banking-operating-software-to-transform-customer-experience/) |
| GCB Bank | Oracle FLEXCUBE | [2021 annual report](https://www.gcb.com.gh/downloads/reports/110-gcb-2021-annual-report/file#page=26) |
| Ecobank Group | Oracle FLEXCUBE, Oracle Banking Digital Experience, Newgen IBPS, Finastra Omnilus, China Systems Eximbill and Calypso | [2024 group prospectus, p.113](https://www.rns-pdf.londonstockexchange.com/rns/7594H_1-2024-10-10.pdf#page=113) |

## Documented telecom targets

- MTN Ghana: Tecnotree Digital Transformation Suite 5
  ([Tecnotree announcement](https://www.tecnotree.com/investors_eng/releases/tecnotree-launches-total-digital-transformation-suite-for-enterprises-and-customers-of-mtn-ghana/?p=4251370)).
- MTN Ghana Mobile Money: Ericsson Wallet/Fintech Platform
  ([Ericsson announcement](https://www.ericsson.com/en/press-releases/1/2026/ericsson-and-mtn-group-fintech-modernize-mobile-money-platform-to-support-ambition-2030)).
- MTN Ghana: RightCom XP customer experience management
  ([RightCom case study](https://rightcom.com/clients/mtn-ghana-rightcom-xp-customer-experience/)).
- Telecel Ghana: UNIK-CRM, described in an employer job listing; obtain a current
  employer-approved test environment before claiming support.
- AT Ghana: current internal vendor/software not verified. Do not guess.

Additional research targets, not claims of installations at named Ghanaian
companies: SAP, Oracle Siebel/BRM, Salesforce, Amdocs, Pega, service desks,
Citrix/remote desktops and web-based custom CRM; Microsoft Access and Office.
Inspect whether each exposes UIA, MSAA, IA2, Java Access Bridge, DOM or an approved
vendor API. Use manual OCR only with organizational approval. Do not bypass
authentication, remote access controls, protected fields or audit controls.

## Studio, DJ and live-performance Windows targets

| Product | Workflow priority |
|---|---|
| REAPER, Pro Tools, Cubase/Nuendo, Studio One | Track creation, editing, recording, mixer, routing, export |
| [Ableton Live Suite 12.3+](https://www.ableton.com/stem-separation-in-ableton-live/) | Session/Arrangement, clips/scenes, launch quantization, separation and mixing |
| [FL Studio](https://www.image-line.com/fl-studio) | Pattern sequencing, piano roll, samples and mixer |
| [Akai MPC](https://www.akaipro.com/stems/) | Pads, sampler, sequences, stems |
| VirtualDJ | Two decks, load/preview/release, beat match, stem and loop controls |
| [Serato DJ Pro](https://serato.com/dj/pro) | Crates, loops, sampler, stems, cue output |
| [rekordbox](https://rekordbox.com/en/support/faq/stems-7/) | Library, decks, cue, stem controls |
| [Traktor Pro 4](https://www.native-instruments.com/blogs/blog/how-to-mix-stems) | Decks, stems, cue and mixer |
| [djay Pro for Windows](https://help.algoriddim.com/user-manual/djay-pro-windows/performance-tools) | Neural Mix, looping, section jump, sampler, headphone output |
| [Gig Performer](https://gigperformer.com/features-and-benefits) | Setlist, backing tracks, rackspaces, plugin routing |
| [Cantabile](https://www.cantabilesoftware.com/) | Live MIDI, VST instruments, setlists, routing |
| [Steinberg SpectraLayers](https://www.steinberg.net/spectralayers/) | Stem/layer navigation and separation |
| RipX, Moises desktop/plugin, Mixxx | Investigate Windows build, exposed controls and vendor interfaces; distinguish stable release features from prereleases |

MultiTracks Playback and Loop Community Prime are important live/worship workflows
but their Mac/iOS clients are not directly controlled by a Windows screen reader.
Test Windows-compatible alternatives and any officially supported web interface separately.

## What the current Kasa change provides

- Kasa+Alt+Shift+B: account/customer, amounts, transactions, enquiries, messages/status.
- Kasa+Alt+Shift+T: subscribers, service plans, billing, cases and status.
- Kasa+Alt+Shift+L: stems, loops, tempo/click, routing, tracks/transport and setlist.
- These are explicit task profiles, not automatic vendor recognition. They group
  existing foreground Windows UIA labels and supplied values; no hidden data,
  inferred enabled/muted state, synthetic clicks or native product integration.
- Banking/telecom cannot move focus or execute transactions. Credential-labelled
  subtrees and protected/hidden controls are excluded where identified. They
  refuse to open with the speech transcript viewer active. Confidential data
  can still be spoken or retained in ordinary speech history; use an offline
  voice, private headphones and approved test data. Watchdog logs contain counts
  and component codes rather than the field content.
- In 0.55.70, banking and telecom review additionally uses explicit foreground
  field labels, grid positions, table headers and editable/read-only states where
  the accessibility provider exposes them. Telecom adds D for records and tables.
- In 0.55.80, F returns to captured focus, M cycles marked required fields and V
  cycles fields reported invalid. G cycles verified grids; arrows, H and K read
  exposed adjacent cells, rows and columns without sending native actions.
  Only explicit provider information and same-window safe relationships are used;
  missing fields and errors remain unknown, and this is not transaction validation.
  Test with unlabeled edits with a linked label, repeated cell values with different
  headers, explicit zero-based positions, missing relationships and protected fields.
  No vendor integration or production-data test is implied.
- Music review may move focus only, not launch a clip, change audio routing or
  actually mute a stem; test native actions separately.

## Acceptance gates before declaring a product supported

1. Record exact product/edition/version, Windows build, UI technology, hardware
   and a sanitized reproduction. No production customer data or credentials.
2. Banking: navigate training customer search, account record, balance, statement,
   transaction form and validation/status, without sending a payment. Test a real
   employer sandbox for any approved transaction workflow separately.
3. Telecom: navigate demo subscriber search, plan/bundle, billing status and
   ticket resolution. Never modify a real SIM, service or billing account in tests.
4. Studio: import a demo song; navigate and identify tracks and plugin controls;
   record/edit, verify state, save/export. Test native bridges per version.
5. Live music: load a demo loop, trigger/stop at the intended boundary, verify BPM,
   select and verify stems, navigate section/setlist, route click/guide/Kasa speech
   to a separate headphone endpoint and confirm the audience output acoustically.
   Confirm no accidental deck stop, clip activation or routing change.
6. Test keyboard-only flow for Kasa Standard, Classic and Navigator on desktop
   and laptop. Test focus changes, missing/inaccessible controls, uncertain
   values, hung providers, watchdog recovery and no unintended actions. Track
   real Windows acceptance results separately from synthetic unit tests.
