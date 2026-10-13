import os
import warnings
from pathlib import Path

import pytest
from selenium import webdriver
from selenium.common.exceptions import WebDriverException


def pytest_addoption(parser):
    parser.addoption("--browser", choices=["chrome", "edge"], default="chrome")
    parser.addoption("--allow-admin-bootstrap", action="store_true", default=False)


@pytest.fixture
def browser(request):
    os.environ.setdefault("SE_AVOID_STATS", "true")
    choice = request.config.getoption("--browser")
    options = webdriver.ChromeOptions() if choice == "chrome" else webdriver.EdgeOptions()
    if os.environ.get("SELENIUM_HEADLESS", "true") != "false":
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # Hosted Linux runners can restrict Chromium sandbox/user namespaces.
        # These flags apply only to disposable CI browsers against our local stack.
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
    attempts = 2 if os.environ.get("GITHUB_ACTIONS") == "true" and choice == "edge" else 1
    for attempt in range(attempts):
        driver = (
            webdriver.Chrome(options=options)
            if choice == "chrome"
            else webdriver.Edge(options=options)
        )
        try:
            # Check the renderer without contacting the application. Only failed
            # browser startup may be retried; application tests are never retried.
            driver.set_page_load_timeout(15)
            driver.get("data:text/html,<title>WebDriver ready</title>")
            assert driver.title == "WebDriver ready"
            break
        except WebDriverException:
            driver.quit()
            if attempt + 1 == attempts:
                raise
            warnings.warn("Edge renderer startup failed; creating a fresh browser.", stacklevel=1)
    driver.set_page_load_timeout(30)
    driver.set_script_timeout(20)
    try:
        yield driver
        if getattr(request.node, "failed", False):
            destination = Path("test-results/selenium")
            destination.mkdir(parents=True, exist_ok=True)
            try:
                driver.save_screenshot(str(destination / f"{request.node.name}-{choice}.png"))
            except WebDriverException:
                warnings.warn(
                    "Browser was unresponsive; failure screenshot unavailable.", stacklevel=1
                )
    finally:
        driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        item.failed = report.failed
