"""Real WebDriver tests against the live local Docker + Keycloak + SMTP stack."""

import os
import re
import secrets
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

BASE = os.getenv("E2E_URL", "http://localhost:5173")
MAIL = os.getenv("MAILPIT_URL", "http://127.0.0.1:8025")
ROOT = Path(__file__).resolve().parents[2]


def wait(browser):
    return WebDriverWait(browser, 20)


def fill(browser, name, value):
    element = wait(browser).until(EC.visibility_of_element_located((By.NAME, name)))
    element.clear()
    element.send_keys(value)


def button(browser, text):
    wait(browser).until(
        EC.element_to_be_clickable(
            (
                By.XPATH,
                f'//button[normalize-space(.)="{text}"] | //input[@type="submit" and @value="{text}"]',
            )
        )
    ).click()


def link(browser, text):
    wait(browser).until(EC.element_to_be_clickable((By.LINK_TEXT, text))).click()


def text_present(browser, text):
    wait(browser).until(lambda b: text in b.find_element(By.TAG_NAME, "body").text)


def at(browser, path):
    wait(browser).until(lambda b: urlsplit(b.current_url).path == path)


def account(browser, prefix="selenium"):
    email = f"{prefix}-{secrets.token_hex(6)}@example.com"
    password = secrets.token_urlsafe(24)
    browser.get(BASE + "/register")
    fill(browser, "name", "Selenium Tester")
    fill(browser, "email", email)
    fill(browser, "password", password)
    button(browser, "Create account")
    text_present(browser, "Check your email")
    return email, password


def login(browser, email, password):
    browser.get(BASE + "/login")
    fill(browser, "email", email)
    fill(browser, "password", password)
    button(browser, "Sign in")
    at(browser, "/dashboard")


def email_link(browser, email, path, subject=None):
    def delivered(_):
        response = httpx.get(MAIL + "/api/v1/messages", timeout=5)
        response.raise_for_status()
        for message in response.json()["messages"]:
            if any(to["Address"] == email for to in message["To"]):
                if subject and message["Subject"] != subject:
                    continue
                body = httpx.get(MAIL + "/api/v1/message/" + message["ID"], timeout=5).json()[
                    "Text"
                ]
                match = re.search(r"http://localhost:" + path + r"\S+", body)
                if match:
                    return match.group(0)
        return False

    return wait(browser).until(delivered)


def api(browser, path, method="GET", body=None, csrf=True):
    return browser.execute_async_script(
        """
      const [path, method, body, csrf, done] = arguments;
      (async () => {
        const headers = {'Content-Type':'application/json'};
        if (method !== 'GET' && csrf) {
          const r = await fetch('/api/auth/csrf', {credentials:'include'});
          headers['X-CSRF-Token'] = (await r.json()).token;
        }
        const r = await fetch('/api'+path, {method,headers,credentials:'include',
          ...(body === null ? {} : {body:JSON.stringify(body)})});
        done({status:r.status,body:await r.json()});
      })().catch(e=>done({error:e.message}));
    """,
        path,
        method,
        body,
        csrf,
    )


def test_registration_login_profile_logout_and_route_guards(browser):
    browser.get(BASE + "/dashboard")
    at(browser, "/login")
    email, password = account(browser)
    login(browser, email, password)
    assert browser.get_cookie("authforge")["httpOnly"] is True
    assert browser.get_cookie("authforge")["sameSite"] == "Lax"
    assert browser.execute_script("return localStorage.length") == 0
    button(browser, "Test protected API")
    text_present(browser, "You reached a protected API")
    browser.refresh()
    text_present(browser, "Welcome in, Selenium.")
    link(browser, "My account")
    fill(browser, "name", "Updated Selenium")
    button(browser, "Save profile")
    text_present(browser, "Profile saved.")
    browser.refresh()
    assert (
        wait(browser)
        .until(EC.visibility_of_element_located((By.NAME, "name")))
        .get_attribute("value")
        == "Updated Selenium"
    )
    button(browser, "Sign out")
    at(browser, "/login")
    browser.get(BASE + "/dashboard")
    at(browser, "/login")
    browser.set_window_size(390, 844)
    assert browser.execute_script("return document.documentElement.scrollWidth <= innerWidth")


def test_email_verification_resend_and_one_time_link(browser):
    email, password = account(browser, "verify")
    original = email_link(browser, email, "5173/verify#token=")
    login(browser, email, password)
    link(browser, "My account")
    button(browser, "Resend verification")
    text_present(browser, "an email is on its way")
    # Newest message must differ from the initial delivery.
    latest = wait(browser).until(
        lambda b: url if (url := email_link(b, email, "5173/verify#token=")) != original else False
    )
    browser.get(original)
    button(browser, "Verify email")
    text_present(browser, "Invalid or expired link")
    browser.get(latest)
    button(browser, "Verify email")
    text_present(browser, "Email verified.")
    browser.get(BASE + "/dashboard")
    text_present(browser, "Email verified")
    browser.get(latest)
    button(browser, "Verify email")
    text_present(browser, "Invalid or expired link")


def test_password_reset_and_old_password_rejection(browser):
    email, password = account(browser, "reset")
    browser.get(BASE + "/forgot")
    fill(browser, "email", email)
    button(browser, "Send reset link")
    text_present(browser, "an email is on its way")
    recovery = email_link(browser, email, "5173/reset#token=")
    browser.get(recovery)
    new_password = secrets.token_urlsafe(24)
    fill(browser, "password", new_password)
    button(browser, "Update password")
    text_present(browser, "Password reset.")
    browser.get(BASE + "/login")
    fill(browser, "email", email)
    fill(browser, "password", password)
    button(browser, "Sign in")
    text_present(browser, "Invalid email or password")
    login(browser, email, new_password)
    browser.get(recovery)
    fill(browser, "password", secrets.token_urlsafe(24))
    button(browser, "Update password")
    text_present(browser, "Invalid or expired link")


def test_change_password_revokes_session(browser):
    email, password = account(browser, "change")
    login(browser, email, password)
    link(browser, "My account")
    new_password = secrets.token_urlsafe(24)
    fill(browser, "current_password", password)
    fill(browser, "new_password", new_password)
    button(browser, "Update password")
    at(browser, "/login")
    login(browser, email, new_password)


def test_backend_permissions_and_csrf_from_browser(browser):
    email, password = account(browser, "denied")
    login(browser, email, password)
    assert api(browser, "/admin/users")["status"] == 403
    assert (
        api(browser, "/auth/profile", "PATCH", {"name": "Forbidden"}, csrf=False)["status"] == 403
    )
    browser.get(BASE + "/admin")
    text_present(browser, "You do not have access")


def test_admin_user_management(browser, request):
    if not request.config.getoption("--allow-admin-bootstrap"):
        pytest.skip("Explicit local test-account administrator bootstrap required")
    email, password = account(browser, "admin")
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "backend",
            "python",
            "-m",
            "app.infrastructure.admin",
            email,
            "admin",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )
    login(browser, email, password)
    link(browser, "Members")
    text_present(browser, "Verify your email before accessing member management.")
    assert api(browser, "/admin/users")["status"] == 403
    assert api(browser, "/admin/roles")["status"] == 403
    browser.get(email_link(browser, email, "5173/verify"))
    button(browser, "Verify email")
    text_present(browser, "Email verified.")
    browser.get(BASE + "/admin")
    text_present(browser, "People & permissions.")
    # Exercise server-backed pagination and change only this disposable test admin.
    locator = (By.CSS_SELECTOR, f'select[aria-label="Role for {email}"]')
    for _ in range(100):
        wait(browser).until(lambda b: len(b.find_elements(By.CSS_SELECTOR, "tbody tr")) > 0)
        if browser.find_elements(*locator):
            break
        previous = browser.find_element(By.CSS_SELECTOR, "tbody").text
        button(browser, "Next")
        wait(browser).until(lambda b: b.find_element(By.CSS_SELECTOR, "tbody").text != previous)
    Select(wait(browser).until(EC.element_to_be_clickable(locator))).select_by_visible_text(
        "member"
    )
    # Wait for the mutation and auth refresh; navigating early can abort the request.
    at(browser, "/login")
    login(browser, email, password)
    assert api(browser, "/admin/users")["status"] == 403


def test_keycloak_registration_verified_login_and_sso_reuse(browser):
    email = f"sso-{secrets.token_hex(6)}@example.com"
    browser.get(BASE + "/login")
    button(browser, "Continue with SSO")
    wait(browser).until(lambda b: urlsplit(b.current_url).port == 8080)
    params = parse_qs(urlsplit(browser.current_url).query)
    assert params["code_challenge_method"] == ["S256"]
    assert params["nonce"]
    link(browser, "Register")
    fill(browser, "firstName", "Selenium")
    fill(browser, "lastName", "SSO")
    fill(browser, "email", email)
    button(browser, "Register")
    text_present(browser, "verify your email")
    browser.get(email_link(browser, email, "8080/"))
    fill(browser, "password-new", secrets.token_urlsafe(24))
    password = browser.find_element(By.NAME, "password-new").get_attribute("value")
    fill(browser, "password-confirm", password)
    button(browser, "Submit")
    at(browser, "/dashboard")
    text_present(browser, "Email verified")
    button(browser, "Test protected API")
    text_present(browser, "You reached a protected API")
    link(browser, "My account")
    text_present(browser, "Your password and email are managed by Keycloak")
    assert not browser.find_elements(By.NAME, "new_password")
    button(browser, "Sign out")
    at(browser, "/login")
    button(browser, "Continue with SSO")
    at(browser, "/dashboard")
