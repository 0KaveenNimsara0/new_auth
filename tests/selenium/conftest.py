import os
from pathlib import Path

import pytest
from selenium import webdriver


def pytest_addoption(parser):
    parser.addoption("--browser", choices=["chrome", "edge"], default="chrome")
    parser.addoption("--allow-admin-bootstrap", action="store_true", default=False)


@pytest.fixture
def browser(request):
    os.environ.setdefault("SE_AVOID_STATS", "true")
    choice = request.config.getoption("--browser")
    options = webdriver.ChromeOptions() if choice == "chrome" else webdriver.EdgeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--window-size=1440,1000")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # Hosted Linux runners can restrict Chromium sandbox/user namespaces.
        # These flags apply only to disposable CI browsers against our local stack.
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
    driver = (
        webdriver.Chrome(options=options) if choice == "chrome" else webdriver.Edge(options=options)
    )
    driver.set_page_load_timeout(30)
    driver.set_script_timeout(20)
    yield driver
    if getattr(request.node, "failed", False):
        destination = Path("test-results/selenium")
        destination.mkdir(parents=True, exist_ok=True)
        driver.save_screenshot(str(destination / f"{request.node.name}-{choice}.png"))
    driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call":
        item.failed = report.failed
