# Digital Work Platform UI/UX Specification

## 1. Product experience

Digital Work Platform (DWP) is one product with two connected experiences: a public marketplace for discovering work and talent, and a signed-in workspace for completing the work lifecycle. One account can use worker and employer capabilities. The active role and organization must always be visible when they affect the available actions.

The interface should feel clear, reliable, and approachable. Use the supplied screenshots as visual direction for clean marketplace search and information-rich dashboards. Treat their brand names, people, figures, ratings, and hiring features as examples only. DWP screens must use real platform data and DWP terminology.

## 2. Visual direction

- **Style:** modern, minimal, professional, and calm.
- **Primary palette:** blue actions and highlights over white surfaces and a very light slate background.
- **Typography:** Inter, with system sans-serif fallbacks.
- **Icons:** consistent outline icons; the web client currently uses Lucide.
- **Shape:** 12 px default card and dialog radius; smaller controls use 8 px.
- **Density:** spacious public pages; compact, scannable dashboards; touch-friendly mobile controls.
- **Theme:** light mode for the first release. Dark mode can follow after core flows are stable.

### Color tokens

| Token | Value | Use |
| --- | --- | --- |
| `primary` | `#2563EB` | Main actions, active navigation, links |
| `primary-strong` | `#1E40AF` | Pressed states and emphasis |
| `navy` | `#0F172A` | Main text and dark navigation surfaces |
| `primary-soft` | `#DBEAFE` | Selected backgrounds, tags, subtle highlights |
| `surface` | `#FFFFFF` | Cards, menus, dialogs |
| `canvas` | `#F8FAFC` | Main application background |
| `text` | `#0F172A` | Primary text |
| `text-muted` | `#64748B` | Supporting text and metadata |
| `border` | `#E2E8F0` | Dividers, input outlines, card edges |
| `success` | `#16A34A` | Approved, paid, completed |
| `warning` | `#D97706` | Pending, approaching deadline, needs attention |
| `danger` | `#DC2626` | Failed, declined, destructive actions |

Status must use a text label and icon as well as color. Color alone cannot communicate a work state.

### Type and spacing

- Use Inter for headings, body text, labels, and numeric summaries. Use tabular numerals for amounts and dashboard metrics.
- Public landing page headline: 48–64 px on wide desktop, 36–44 px on small desktop/tablet, 32–38 px on mobile.
- Application page titles: 28–36 px desktop and 24–28 px mobile. Body text: 14–16 px. Metadata: at least 12 px, with adequate contrast.
- Use a 4 px base spacing scale: 4, 8, 12, 16, 24, 32, 48, 64.
- Keep paragraph line length around 60–75 characters. Use sentence case for labels and headings.

## 3. Responsive layout rules

| Screen width | Layout behavior |
| --- | --- |
| `>= 1200 px` | Full desktop navigation, 12-column grid, dashboard sidebars, multi-column cards |
| `768–1199 px` | Compact sidebar or top navigation, 8-column grid, fewer dashboard columns |
| `< 768 px` | Mobile-first app bar and bottom navigation, stacked content, full-width cards, touch controls |

- Desktop content max width: 1280 px. Keep the main workspace aligned to a consistent left edge.
- Desktop workspace uses a 232–256 px sidebar. It may collapse to icons when space is limited.
- Mobile uses a compact app bar and bottom navigation. Filters and secondary actions open as sheets or full-screen routes.
- Tables become cards or horizontally scrollable data views on narrow screens. Never shrink text until it becomes difficult to read.
- Respect safe areas, keyboard insets, and device text scaling on Android and iOS.

## 4. Information architecture

### Public experience

- Home
- Find work
- Hire talent / For employers
- Work categories
- Sign in and create account
- Help and API documentation

### Worker workspace

- Overview
- Find work
- Applications
- My tasks
- Earnings and wallet
- Messages (future)
- Profile and settings

### Employer workspace

- Overview
- Post work
- Projects and assignments
- Talent
- Applications
- Submissions and review
- Workforce
- Finance
- Messages (future)
- Organization settings

### Quality and administration

- Quality review queue, work audit, and revision requests
- Admin overview, user and organization management, listing moderation, finance and disputes

Quality and administration are separate permissioned workspaces. They use the shared design system but must not appear as ordinary worker/employer controls unless the user has the required role.

## 5. Screen definitions

### 5.1 Public landing page

**Purpose:** Explain the platform and direct visitors to find work or post work.

**Desktop composition:**

1. Compact white header with the WorkPlatform wordmark and Find work, Hire talent, and Sign up actions.
2. Rounded pale-blue two-column hero. The left side says **Work without boundaries.**, gives one sentence about opportunities and talent, then stacks **Find work** and **Post a job** actions. The right side uses the blue connected-worker illustration.
3. Centered **Explore work categories** title followed by six outlined cards: AI & Data, Development, Design, Writing, Support, and Marketing. Use three columns on web and two on a narrow phone.
4. Continue below the reference composition with searchable opportunity cards so the landing page remains connected to live work.

**Mobile composition:** Keep the same wordmark, headline, pale-blue surface, two actions, illustration, and category cards. Stack the hero copy and buttons above the illustration, then show the category cards in two columns. Put opportunity search and cards below the categories.

### 5.2 Marketplace and listing details

- Search, category, location/work mode, access type, compensation, and deadline filters.
- Desktop: filter row or left filter panel with a two-column or three-column opportunity grid/list.
- Mobile: a prominent search field, horizontal category chips, a Filter button opening a bottom sheet, and one-column cards.
- Cards show title, organization, category, work mode, compensation and currency, deadline, and whether the work uses applications or managed assignment.
- Listing details put the description, requirements, payment terms, deadlines, and application/assignment action in a clear order.
- Preserve the original currency. Display money with locale-aware formatting and never imply a pay period unless the listing defines one.

### 5.3 Worker dashboard

**Desktop:** Match the approved dashboard reference: a fixed deep-navy sidebar with Overview, Find work, My tasks, Applications, Earnings, Messages, Profile, and Settings; a light content canvas; a slim title bar; a bright blue welcome banner; three compact metric cards; recommended opportunity rows; and an earnings chart. Populate figures from the API. Show “Not rated” until a scored accuracy metric exists, and show a clear empty chart state until ledger payments exist.

**Mobile:** Keep the same welcome banner, three metrics, recommended work, and earnings section in a single column. Use a compact Worker dashboard app bar and bottom navigation for Overview, Tasks, Applications, and Earnings. Keep Find work available from the app bar.

Avoid invented “accuracy” or performance scores unless the product defines and calculates them. Empty states should offer the next useful action instead of showing placeholder metrics.

### 5.4 Employer dashboard

**Desktop:** Employer sidebar with Overview, Post work, Projects, Talent, Applications, Submissions, Workforce, Finance, and Organization settings. The overview shows real counts for open listings, active assignments, pending reviews, and spending; quick actions; project progress; and recent activity.

**Mobile:** Bottom navigation for **Home**, **Projects**, **Talent**, and **Profile**. A visible **Post work** action sits near the top of Home. Show pending reviews and active project progress before secondary business metrics.

Organization identity and active organization appear in the app bar or workspace switcher. Changing organization must be deliberate and clear.

### 5.5 Work execution and quality review

This is a key DWP experience, and its layout changes by category while keeping common controls consistent.

- **Desktop:** Split workspace with instructions and requirements on one side and the work artifact/tool on the other. Keep assignment status, deadline, save state, and submit action visible.
- **Mobile:** Full-screen task route with a compact status header, collapsible instructions, category-specific viewer or tool, and a persistent bottom action area.
- Support task instructions, image/video/document viewing, annotation tools where relevant, save/progress state, a submission form, and confirmation before final submission.
- Reviewers see the submitted work, rubric or requirements, prior revisions, review comments, and clear **Approve** or **Request revision** actions.
- A revision request must show the reviewer’s notes and what the worker should do next.

### 5.6 Applications, assignments, and history

Use the same status vocabulary across web and mobile: Draft, Open, Pending, Active, Submitted, Revision requested, Approved, Declined, Withdrawn, Cancelled, and Disputed where supported by the API. Each item shows its current status, responsible person, deadline, compensation, and next available action.

### 5.7 Authentication and profile

- Log in and Sign up share one entry surface with tabs for the requested action and two account choices: Jobseeker / Worker and Employer.
- After authentication, route the user to the selected workspace. Employer sign-up opens organization setup when the account has no employer organization yet.
- Keep one identity for both workspaces; allow users to switch between Worker and Employer after sign-in without registering a second account.
- Use short, focused sign-in and registration forms with clear validation and password visibility control.
- Keep one account for worker and employer capabilities. Explain profile completion and organization creation in context.
- Show verification state honestly; do not display a verified badge until the backend confirms verification.
- Provide accessible labels, inline error text, and a clear recovery path.

## 6. Shared components

- Buttons: primary filled blue, secondary outlined, tertiary text, and clearly separated destructive action.
- Inputs: labels above fields, helper/error text below, visible focus ring, and meaningful placeholders only where needed.
- Cards: white surface, 1 px border, 12 px radius, 16–24 px internal padding. Use elevation sparingly.
- Status badges: icon plus text and semantic color.
- Tables: sticky headers where useful, readable row spacing, empty state, and responsive card transformation.
- Dialogs: confirm consequential actions; use a mobile full-screen sheet when a dialog would be cramped.
- Toasts: brief confirmation or error; persistent problems also appear inline.
- Navigation: active state uses blue plus text/icon weight; do not rely only on a color change.
- Charts: include a title, date range, accessible summary, and empty state. Never fabricate data.

## 7. Interaction and state behavior

Every data-driven screen defines loading, success, empty, error, offline, and permission-denied states. Preserve entered form values after recoverable errors. Use skeletons for stable card layouts and a clear retry action when a request can be repeated.

Confirm publishing, assigning, approving, declining, withdrawing, cancelling, and submitting final work. After an action, update the visible status and explain the next step. Prevent double submission while a request is pending.

## 8. Accessibility and localization

- Meet WCAG AA contrast for text and controls.
- Support keyboard navigation on web, visible focus, semantic headings, accessible names, and screen-reader announcements for state changes.
- Touch targets should be at least 44 × 44 px where practical.
- Do not encode meaning by color alone. Respect reduced-motion settings.
- Format currency and dates for the user’s locale while retaining the listing’s currency and canonical timestamps from the API.
- Allow long names, translated labels, and larger text without clipping essential actions.

## 9. Design-to-code structure

Implement shared foundations first, then reusable components, role layouts, and screens:

```text
design-system/
  foundations/   colors, type, spacing, breakpoints
  components/    buttons, fields, cards, status, dialogs, navigation
  layouts/       public, worker, employer, quality, administration
  web/           public pages and responsive workspace screens
  mobile/        worker, employer, task, and profile routes
```

Web and Flutter should share token names and interaction rules, while using platform-appropriate navigation and controls. Do not force identical layouts across form factors.

## 10. Delivery order

1. Build the token and component foundations from the palette and spacing rules above.
2. Finalize public landing and marketplace screens for web and mobile.
3. Build worker overview, applications, tasks, and wallet screens against real API data.
4. Build employer overview, listing creation, projects, applications, and review screens.
5. Design and implement category-specific execution and quality-review workspaces.
6. Add admin and broader operational views after role permissions and workflows are defined.

This document defines the product UI direction. It does not replace backend authorization or API validation; the server remains authoritative for permissions and work state.
