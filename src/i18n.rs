//! English source strings are the fallback. Locales are embedded, never fetched.
use serde::{Deserialize, Serialize};
use std::{cell::Cell, collections::BTreeMap, sync::LazyLock};

pub type Labels = BTreeMap<String, String>;
static EN: LazyLock<Labels> = LazyLock::new(Labels::new);
static ES: LazyLock<Labels> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../locales/es.json")).expect("Spanish catalog")
});
static RU: LazyLock<Labels> = LazyLock::new(|| {
    serde_json::from_str(include_str!("../locales/ru.json")).expect("Russian catalog")
});

#[derive(Debug, Default, Clone, Copy, Deserialize, Serialize, Eq, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Locale {
    Es,
    Ru,
    #[default]
    #[serde(other)]
    En,
}

impl Locale {
    pub fn web(self) -> &'static str {
        match self {
            Self::En => "en-US",
            Self::Es => "es-ES",
            Self::Ru => "ru-RU",
        }
    }
    pub fn labels(self) -> &'static Labels {
        match self {
            Self::En => &EN,
            Self::Es => &ES,
            Self::Ru => &RU,
        }
    }
    pub fn translate(self, key: &str) -> &str {
        self.labels().get(key).map(String::as_str).unwrap_or(key)
    }
}

thread_local! { static CURRENT: Cell<Locale> = const { Cell::new(Locale::En) }; }

pub fn select(locale: Locale) {
    CURRENT.set(locale);
}

pub fn tr(key: &str) -> &str {
    CURRENT.get().translate(key)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn english_by_default_and_after_migration() {
        let old: crate::library::Library =
            serde_json::from_str(r#"{"languages":["ru-RU"]}"#).unwrap();
        assert_eq!(old.locale.web(), "en-US");
        assert_eq!(
            serde_json::from_str::<Locale>(r#""unknown""#).unwrap(),
            Locale::En
        );
        assert_eq!(Locale::En.translate("New tab"), "New tab");
        for locale in [Locale::Ru, Locale::Es] {
            assert_ne!(locale.translate("New tab"), "New tab");
            assert_eq!(
                locale.translate("Missing translation"),
                "Missing translation"
            );
        }
    }
    #[test]
    fn catalogs_use_the_same_english_keys_and_placeholders() {
        assert!(RU.keys().eq(ES.keys()));
        let tokens = |s: &str| {
            let mut result: Vec<_> = s
                .split('{')
                .skip(1)
                .map(|p| p.split('}').next().unwrap().to_owned())
                .collect();
            result.sort();
            result
        };
        for table in [&*ES, &*RU] {
            for (key, value) in table.iter() {
                assert!(!value.is_empty() && !value.contains(['<', '>']));
                assert_eq!(tokens(key), tokens(value), "{key}");
            }
        }
    }
}
