"""Page objects own browser synchronization. Tests own their assertions."""

from selenium.common.exceptions import StaleElementReferenceException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.client import fixture_port


class Storefront:
    """Click handlers set a busy phase synchronously before starting each fetch."""

    def __init__(self, driver: WebDriver, url: str):
        fixture_port(url)
        self.driver = driver
        self.wait = WebDriverWait(
            driver, 6, poll_frequency=0.05, ignored_exceptions=(StaleElementReferenceException,)
        )
        self.driver.get(url + "/")
        self._settled()

    def _settled(self):
        # Treat validation errors as settled. They are legitimate outcomes for tests.
        self.wait.until(
            lambda d: (
                d.find_element(By.TAG_NAME, "body").get_attribute("data-phase")
                in {"ready", "error", "confirmed"}
            ),
            "Shop did not finish its request.",
        )

    @staticmethod
    def _locator(name):
        return By.CSS_SELECTOR, f'[data-test="{name}"]'

    def element(self, name):
        return self.wait.until(EC.visibility_of_element_located(self._locator(name)))

    def read(self, name):
        return self.element(name).text

    def enabled(self, name):
        return self.element(name).is_enabled()

    def use(self, name):
        button = self.wait.until(EC.element_to_be_clickable(self._locator(name)))
        button.click()
        self._settled()
        return self

    def add(self, sku):
        return self.use("add-" + sku)

    def apply(self, code):
        field = self.element("promo")
        field.clear()
        field.send_keys(code, Keys.ENTER)
        self._settled()
        return self

    def viewport(self):
        return self.driver.execute_script(
            "return [window.innerWidth, document.documentElement.scrollWidth]"
        )
