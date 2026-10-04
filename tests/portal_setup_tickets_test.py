"""QA460 — Portal E2E for pt.316 IT setup tickets from procurement.
Driven via Playwright in the Vite SPA at /api/procurement-portal/#/...
"""
import asyncio, re, json, time
from playwright.async_api import async_playwright

PORTAL = "https://nishka-one-preview-5.preview.emergentagent.com/api/procurement-portal/"

async def login(page, emp_id, password):
    await page.goto(PORTAL)
    await page.wait_for_selector('[data-testid="login-id"]', timeout=15000)
    await page.fill('[data-testid="login-id"]', emp_id)
    await page.fill('[data-testid="login-password"]', password)
    await page.click('[data-testid="login-submit"]')
    await page.wait_for_timeout(2500)

async def logout(page):
    try:
        await page.click('text=Sign out', timeout=3000)
        await page.wait_for_timeout(1500)
    except Exception:
        pass

async def nav_hash(page, path):
    clean = path.lstrip('#').lstrip('/')
    await page.goto(f"https://nishka-one-preview-5.preview.emergentagent.com/api/procurement-portal/{clean}")
    await page.wait_for_timeout(3000)

async def approve_current_stage(page, note="QA460 approved on behalf by admin"):
    await page.wait_for_selector('[data-testid="pr-approve-btn"]', timeout=15000)
    await page.click('[data-testid="pr-approve-btn"]')
    await page.wait_for_selector('[data-testid="pr-action-note"]', timeout=5000)
    await page.fill('[data-testid="pr-action-note"]', note)
    await page.click('[data-testid="pr-action-confirm"]')
    await page.wait_for_timeout(2500)

async def get_pr_id_from_list(page):
    # First row link href pattern /#/requisitions/<id>
    link = await page.query_selector('a[href*="/requisitions/"]')
    if not link:
        return None
    href = await link.get_attribute('href')
    m = re.search(r"/requisitions/([a-f0-9\-]+)", href or "")
    return m.group(1) if m else None

async def run():
    results = {"created_prs": [], "created_tickets": [], "steps": [], "errors": []}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True, executable_path='/usr/bin/chromium')
        ctx = await browser.new_context(viewport={"width": 1600, "height": 1200})
        page = await ctx.new_page()
        try:
            # ---- Step 1: Settings toggle ON (superadmin) ----
            await login(page, "superadmin", "25101986")
            await nav_hash(page, "/settings")
            await page.wait_for_timeout(3500)
            el = await page.wait_for_selector('[data-testid="settings-auto-setup-tickets"]', timeout=15000)
            checked = await el.is_checked()
            results["steps"].append({"step": "settings_toggle", "checked": checked})
            print(f"[1] Settings toggle checked = {checked}")

            # ---- Step 2: Login as Bimal 081, New Requisition ----
            await logout(page)
            await login(page, "081", "19061999")
            await nav_hash(page, "/requisitions/new")
            await page.wait_for_selector('[data-testid="pr-type-purchase"]', timeout=15000)
            await page.click('[data-testid="pr-type-purchase"]')
            await page.wait_for_timeout(500)
            await page.click('[data-testid="pr-category-it"]')
            await page.wait_for_timeout(500)
            # Branch HO (should be default or select HO)
            try:
                await page.select_option('[data-testid="pr-branch"]', value='HO')
            except Exception as e:
                print(f"branch select err: {e}")
            await page.fill('[data-testid="pr-justification"]', 'QA460 setup ticket test')
            await page.fill('[data-testid="pr-line-desc-0"]', 'QA460 Zoho Books licence')
            await page.fill('[data-testid="pr-line-qty-0"]', '3')
            await page.fill('[data-testid="pr-line-unit-0"]', 'seats')
            await page.fill('[data-testid="pr-line-price-0"]', '900')
            await page.wait_for_timeout(500)
            await page.click('[data-testid="pr-submit"]')
            await page.wait_for_timeout(3500)
            print("[2] After submit URL:", page.url)
            m = re.search(r"/requisitions/([a-f0-9\-]+)", page.url)
            pr_id = m.group(1) if m else None
            # Try to read PR number from page header
            await page.wait_for_timeout(1000)
            header_text = await page.inner_text('body')
            pr_num_match = re.search(r"PR-\d{4}-\d{4,}", header_text)
            pr_number = pr_num_match.group(0) if pr_num_match else None
            print(f"[2] PR id={pr_id} number={pr_number}")
            results["created_prs"].append({"pr_id": pr_id, "number": pr_number, "note": "Zoho Books QA460"})

            # ---- Step 3: Approve chain via superadmin "Approve on behalf" ----
            await logout(page)
            await login(page, "superadmin", "25101986")
            # Repeatedly open PR and approve
            for stage in range(6):
                await nav_hash(page, f"/requisitions/{pr_id}")
                await page.wait_for_timeout(2500)
                # Check status
                body = await page.inner_text('body')
                if 'approved' in body.lower() and 'awaiting approval' not in body.lower():
                    # Also stop if no approve btn
                    pass
                btn = await page.query_selector('[data-testid="pr-approve-btn"]')
                if not btn:
                    print(f"[3] No more approve btn after {stage} approvals")
                    break
                await approve_current_stage(page, note=f"QA460 stage {stage} approve-on-behalf")
                print(f"[3] Approved stage {stage}")

            # ---- Step 4: Verify setup tickets card ----
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            card = await page.query_selector('[data-testid="pr-setup-tickets"]')
            if card:
                card_text = await card.inner_text()
                print(f"[4] Setup card text:\n{card_text[:400]}")
                results["steps"].append({"step": "setup_card_present", "text": card_text[:400]})
                # Find ticket number
                tkt_match = re.search(r"TKT-\d{4}-\d+", card_text)
                tkt_num = tkt_match.group(0) if tkt_match else None
                print(f"[4] Auto ticket = {tkt_num}")
                if tkt_num:
                    results["created_tickets"].append({"ticket_number": tkt_num, "kind": "auto_software"})
                    # Check auto pill, status pill
                    auto_pill = await page.query_selector(f'[data-testid="pr-setup-auto-{tkt_num}"]')
                    status_pill = await page.query_selector(f'[data-testid="pr-setup-status-{tkt_num}"]')
                    status_txt = await status_pill.inner_text() if status_pill else None
                    print(f"[4] auto_pill present: {bool(auto_pill)}, status={status_txt}")
                    results["steps"].append({"step": "auto_ticket", "number": tkt_num, "has_auto_pill": bool(auto_pill), "status": status_txt})
            else:
                print("[4] pr-setup-tickets card NOT FOUND")
                results["errors"].append("pr-setup-tickets card missing after approval")

            # Timeline + notifications check
            tl = await page.query_selector('[data-testid="pr-timeline"]')
            tl_text = await tl.inner_text() if tl else ""
            nt = await page.query_selector('[data-testid="pr-notifications"]')
            nt_text = await nt.inner_text() if nt else ""
            results["steps"].append({"step": "timeline_notif", "timeline_has_setup": "setup ticket" in tl_text.lower(), "notif_has_setup": "setup ticket" in nt_text.lower()})
            print(f"[4] timeline has 'setup ticket': {'setup ticket' in tl_text.lower()}; notif has: {'setup ticket' in nt_text.lower()}")

            # ---- Step 5: Manual raise (as Bimal) ----
            await logout(page)
            await login(page, "081", "19061999")
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            raise_btn = await page.query_selector('[data-testid="pr-setup-ticket-btn"]')
            print(f"[5] Bimal sees raise btn: {bool(raise_btn)}")
            if raise_btn:
                await raise_btn.click()
                await page.wait_for_selector('[data-testid="pr-setup-modal"]', timeout=5000)
                await page.click('[data-testid="pr-setup-kind-hardware"]')
                # Verify disabled with <5 chars
                await page.fill('[data-testid="pr-setup-details"]', 'abc')
                await page.wait_for_timeout(300)
                disabled_short = await page.is_disabled('[data-testid="pr-setup-confirm"]')
                print(f"[5] confirm disabled when details<5: {disabled_short}")
                await page.fill('[data-testid="pr-setup-details"]', 'QA460 set up the laptop for Rahul with Tally')
                await page.wait_for_timeout(300)
                disabled_long = await page.is_disabled('[data-testid="pr-setup-confirm"]')
                print(f"[5] confirm disabled when details ok: {disabled_long}")
                await page.click('[data-testid="pr-setup-confirm"]')
                await page.wait_for_timeout(3000)
                # Reload card
                card2 = await page.query_selector('[data-testid="pr-setup-tickets"]')
                card2_text = await card2.inner_text() if card2 else ""
                print(f"[5] After manual raise card text:\n{card2_text[:500]}")
                tkts = re.findall(r"TKT-\d{4}-\d+", card2_text)
                print(f"[5] Tickets now: {tkts}")
                results["steps"].append({"step": "manual_raise", "disabled_short": disabled_short, "disabled_long": disabled_long, "tickets": tkts})
                for t in tkts:
                    if not any(x["ticket_number"] == t for x in results["created_tickets"]):
                        results["created_tickets"].append({"ticket_number": t, "kind": "manual_hardware"})

            # ---- Step 6: Tharique 107 — should NOT see raise btn but SHOULD see card ----
            await logout(page)
            await login(page, "107", "31051988")
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            tharique_raise = await page.query_selector('[data-testid="pr-setup-ticket-btn"]')
            tharique_card = await page.query_selector('[data-testid="pr-setup-tickets"]')
            print(f"[6] Tharique: raise_btn present={bool(tharique_raise)}, card present={bool(tharique_card)}")
            results["steps"].append({"step": "tharique_view", "raise_btn": bool(tharique_raise), "card": bool(tharique_card)})

            # ---- Step 7: Lifecycle - Shanbacker 113 records PO, Bimal goods_received ----
            await logout(page)
            await login(page, "113", "02061998")
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            po_btn = await page.query_selector('[data-testid="pr-life-btn-external_po"]')
            if po_btn:
                await po_btn.click()
                await page.wait_for_selector('[data-testid="life-po-number"]', timeout=5000)
                await page.fill('[data-testid="life-po-number"]', 'QA460-PO-1')
                await page.click('[data-testid="life-confirm"]')
                await page.wait_for_timeout(3000)
                print("[7] PO recorded")
            else:
                print("[7] external_po btn not found for Shanbacker")

            await logout(page)
            await login(page, "081", "19061999")
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            gr_btn = await page.query_selector('[data-testid="pr-life-btn-goods_received"]')
            if gr_btn:
                await gr_btn.click()
                await page.wait_for_selector('[data-testid="life-confirm"]', timeout=5000)
                await page.click('[data-testid="life-confirm"]')
                await page.wait_for_timeout(3000)
                print("[7] Goods received recorded")
            else:
                print("[7] goods_received btn not visible for Bimal")

            # Reload and check tickets still present
            await nav_hash(page, f"/requisitions/{pr_id}")
            await page.wait_for_timeout(3000)
            card3 = await page.query_selector('[data-testid="pr-setup-tickets"]')
            if card3:
                c3t = await card3.inner_text()
                tkts3 = re.findall(r"TKT-\d{4}-\d+", c3t)
                results["steps"].append({"step": "lifecycle_tickets_after_gr", "tickets": tkts3, "card_title": c3t.split('\n')[0]})
                print(f"[7] After GR tickets: {tkts3}")

            # ---- Step 8/9: Second small PR + cancel ----
            await nav_hash(page, "/requisitions/new")
            await page.wait_for_selector('[data-testid="pr-type-purchase"]', timeout=15000)
            await page.click('[data-testid="pr-type-purchase"]')
            await page.wait_for_timeout(500)
            await page.click('[data-testid="pr-category-it"]')
            await page.wait_for_timeout(500)
            try:
                await page.select_option('[data-testid="pr-branch"]', value='HO')
            except Exception:
                pass
            await page.fill('[data-testid="pr-justification"]', 'QA460 cancel test')
            await page.fill('[data-testid="pr-line-desc-0"]', 'QA460 HP LaserJet printer')
            await page.fill('[data-testid="pr-line-qty-0"]', '1')
            await page.fill('[data-testid="pr-line-unit-0"]', 'pcs')
            await page.fill('[data-testid="pr-line-price-0"]', '1200')
            await page.click('[data-testid="pr-submit"]')
            await page.wait_for_timeout(3500)
            m2 = re.search(r"/requisitions/([a-f0-9\-]+)", page.url)
            pr2_id = m2.group(1) if m2 else None
            body2 = await page.inner_text('body')
            pr2_num = (re.search(r"PR-\d{4}-\d{4,}", body2) or [None])
            pr2_number = pr2_num.group(0) if pr2_num else None
            print(f"[8] PR2 id={pr2_id} number={pr2_number}")
            results["created_prs"].append({"pr_id": pr2_id, "number": pr2_number, "note": "LaserJet QA460 (cancel test)"})

            # Approve full chain as superadmin
            await logout(page)
            await login(page, "superadmin", "25101986")
            for stage in range(6):
                await nav_hash(page, f"/requisitions/{pr2_id}")
                await page.wait_for_timeout(2500)
                btn = await page.query_selector('[data-testid="pr-approve-btn"]')
                if not btn:
                    print(f"[8] PR2 fully approved after {stage}")
                    break
                await approve_current_stage(page, note=f"QA460 PR2 stage {stage}")

            # Verify auto ticket for PR2
            await page.wait_for_timeout(1500)
            card4 = await page.query_selector('[data-testid="pr-setup-tickets"]')
            card4_text = await card4.inner_text() if card4 else ""
            print(f"[8] PR2 setup card:\n{card4_text[:400]}")
            tkts4 = re.findall(r"TKT-\d{4}-\d+", card4_text)
            auto_tkt2 = tkts4[0] if tkts4 else None
            print(f"[8] PR2 auto ticket = {auto_tkt2}")
            if auto_tkt2:
                results["created_tickets"].append({"ticket_number": auto_tkt2, "kind": "auto_hardware_pr2"})

            # Cancel as Bimal
            await logout(page)
            await login(page, "081", "19061999")
            await nav_hash(page, f"/requisitions/{pr2_id}")
            await page.wait_for_timeout(3000)
            cancel_btn = await page.query_selector('[data-testid="pr-cancel-btn"]')
            if cancel_btn:
                await cancel_btn.click()
                await page.wait_for_selector('[data-testid="pr-action-note"]', timeout=5000)
                await page.fill('[data-testid="pr-action-note"]', 'QA460 not needed')
                await page.click('[data-testid="pr-action-confirm"]')
                await page.wait_for_timeout(3500)
                print("[9] Cancelled")
                await page.reload()
                await page.wait_for_timeout(3000)
                if auto_tkt2:
                    sp = await page.query_selector(f'[data-testid="pr-setup-status-{auto_tkt2}"]')
                    sp_text = await sp.inner_text() if sp else None
                    print(f"[9] Setup ticket {auto_tkt2} status after cancel = {sp_text}")
                    results["steps"].append({"step": "cancel_closes_ticket", "ticket": auto_tkt2, "status_after_cancel": sp_text})
            else:
                print("[9] cancel btn not visible for Bimal")
                results["errors"].append("Bimal cannot see pr-cancel-btn on PR2")

        except Exception as e:
            print(f"FATAL: {e}")
            import traceback; traceback.print_exc()
            results["errors"].append(f"fatal: {e}")
        finally:
            with open('/app/test_reports/qa460_portal_results.json', 'w') as f:
                json.dump(results, f, indent=2)
            print("\n=== RESULTS ===")
            print(json.dumps(results, indent=2))
            await browser.close()

asyncio.run(run())
