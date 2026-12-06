"""Starting articles for the Business Radar Guide. Administrators edit them in the system;
an article that already exists is never overwritten."""

ARTICLES = (
	(
		"1. Getting started",
		"What Business Radar does and where everything is.",
		"""
Business Radar checks your ERPNext data every day and raises an **alert** when it finds something to act on, such as an overdue invoice or negative stock.

## Where to go
Open the **Business Radar** workspace.

| Page | Use it to |
|---|---|
| Radar Overview | See what is open and what needs attention first |
| Alert Center | Work through alerts |
| Monitoring | See whether the checks are healthy |
| Database | Follow table sizes and slow queries (administrators) |

## Who can do what
| Role | Can |
|---|---|
| Business Radar Administrator | Everything, including rules, settings and running checks |
| Business Radar Manager | See and work on alerts |
| Business Radar Analyst | See and work on alerts |
| Business Radar Executive | See alerts and the Overview |
| Business Radar Viewer | See alerts only |

**Important:** a user also needs the normal ERPNext roles that let them see the company and its records. With a Radar role alone, the lists can be empty.

## Your daily routine
1. Open **Radar Overview**.
2. Look at **Needs attention first** and **Nobody yet**.
3. Open each alert, take it, act, and close it.
""",
	),
	(
		"2. Reading the Overview",
		"What each box on the Radar Overview means.",
		"""
- **Open alerts**: everything not yet closed.
- **Severity boxes**: Critical, High, Medium, Low, Informational. Click one to see those alerts.
- **Opened and closed**: alerts per day for the last 30 days. If Opened stays above Closed, work is piling up.
- **Who is it waiting on?**: alerts assigned to you, and alerts nobody has taken.
- **How long open alerts have waited**: start with the oldest.
- **Open by area**: Financial, Sales, Inventory, Operations. Click an area to filter.
- **Business figures**: last 30 days. You only see the figures your roles allow.

Use the **Company** box at the top to switch company.
""",
	),
	(
		"3. Working with alerts",
		"Take an alert, investigate it and close it.",
		"""
## In the Alert Center
- Click a severity button to filter, or search by title.
- **Acknowledge** tells others you have seen it.
- **Assign to me** makes it yours.

## Inside an alert
**What happened** explains the problem, **Evidence** shows the records behind it, and **Recommended actions** suggests what to do.

| Button | When to use it |
|---|---|
| Investigate → Acknowledge | You have seen it |
| Investigate → Start Investigation | You are looking into it |
| Investigate → Action Required | Something must be done |
| Investigate → Resolve | The problem is fixed (give a short reason) |
| Investigate → Dismiss | Not worth acting on (give a reason) |
| Investigate → False Positive | The alert was wrong (give a reason) |
| Collaborate → Assign | Give it to a colleague |
| Collaborate → Add Note | Record what you found |
| Collaborate → Give Feedback | Say whether the alert was correct |

## Good to know
- If a problem is no longer found at the next check, its alert closes by itself.
- After you close an alert, it stays quiet for the rule's **cooldown** time. If the problem is still there afterwards, it opens again.
""",
	),
	(
		"4. Monitoring and checks",
		"How the checks run and how to see their health.",
		"""
Each **rule** is one check. The Monitoring page shows a card per rule:

- **Healthy**: the last run worked.
- **Failing**: the last run had an error. An administrator can read it in the run history.
- **Off**: the rule is disabled.

The small bars show recent runs. Checks run by themselves according to each rule's **frequency**.

Administrators can click **Run now** on one rule, or **Run all checks**. Results appear after about a minute.
""",
	),
	(
		"5. Create your own rule",
		"Watch any DocType without writing code.",
		"""
1. Open **Monitoring** and click **New rule**.
2. Enter a **Rule Name** and **Category**.
3. Choose the **DocType** and the **Field to track**.
4. Choose when to raise an alert (see the table below).
5. For a status, click **Choose values**.
6. Click **Test rule** to see what matches. Nothing is created.
7. Set the **Severity**, write what should be done, and **Save**.

## Choices by field type
| Field type | Choices |
|---|---|
| Date or time | Older than days, due within days, empty, filled |
| Status or link | Is one of, is not one of, empty, filled |
| Number or amount | Greater than, less than, equals |
| Tick box | Ticked, not ticked |
| Text | Equals, empty, filled |

## Examples
- Quotations not changed for 14 days: Quotation, *Last updated*, Older than days, 14.
- Overdue invoices: Sales Invoice, *Status*, Is one of, Overdue.
- Large orders: Sales Order, *Grand Total*, Greater than, 100000.

**Severity bands** (optional) raise the severity as the days or the number grow.
""",
	),
	(
		"6. Track your database",
		"Follow DocType sizes, growth and slow queries. For administrators.",
		"""
## Add DocTypes
On the **Database** page click **Add DocTypes**. Search or choose an app, tick what you want, choose **What to track**, and click **Add**.

- **Number of records**
- **Size on disk**
- **Growth**: raises an issue when something grows quickly over 7 days.

Open a tracked DocType to set an alert for its size or number of records.

## Issues
| Issue | Meaning |
|---|---|
| Slow Query | A query took longer than the limit |
| Large Table | A table is over the size limit |
| Fast Growth | A tracked DocType grew quickly |
| Reclaimable Space | A table holds unused space |

Click **Resolve** when fixed, or **Ignore** to stop seeing it. Business Radar only reports. It never deletes data or changes tables.

Slow queries are recorded from pages and background jobs, with the values removed.
""",
	),
	(
		"7. Settings and common problems",
		"Where the limits are and what to check when something looks wrong.",
		"""
## Business Radar Settings
- **Scheduled Monitoring Enabled**: turns automatic checks on or off.
- **Detection Run Retention (Days)**: how long run history is kept.
- **Slow query threshold**, **Large table threshold**, **Growth alert**: used by the Database page.

## Common problems
| Problem | What to check |
|---|---|
| No alerts at all | Is the rule enabled? Has it run? Do you have ERPNext access to the company? |
| Checks are not running | The scheduler and background worker must be running |
| An alert keeps coming back | The problem is still there. Fix it, or increase the rule's cooldown |
| A page looks old after an update | Reload the page |
""",
	),
)
