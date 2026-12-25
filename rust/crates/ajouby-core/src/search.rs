//! Exact Rust port of AjoubyPDF's `_search_key` text normalization.
//!
//! Reference (ajoubi/library.py and ajoubi/proc_tasks.py):
//!
//! ```python
//! text = unicodedata.normalize("NFKD", str(text or "").casefold())
//! text = "".join(ch for ch in text if not unicodedata.combining(ch))
//! text = "".join(ch for ch in text if not ("\u064b" <= ch <= "\u065f"))
//! text = text.replace("\u0640", "").translate(_AR_SEARCH_MAP)
//! return " ".join(text.split())
//! ```
//!
//! Whitespace collapsing mirrors Python's `str.split()` rather than Rust's
//! `str::split_whitespace()`: Python also treats U+001C..U+001F as
//! whitespace, while Unicode's White_Space property does not.

use caseless::Caseless;
use unicode_normalization::char::canonical_combining_class;
use unicode_normalization::UnicodeNormalization;

/// Unicode version of the tables used by this implementation.
pub const UNICODE_VERSION: &str = "16.0.0";

/// Python `str.isspace()` equivalent for a single scalar value.
#[inline]
fn is_python_space(ch: char) -> bool {
    ch.is_whitespace() || matches!(ch, '\u{001c}'..='\u{001f}')
}

/// Arabic letter normalization table (identical to `_AR_SEARCH_MAP`).
#[inline]
fn map_arabic(ch: char) -> char {
    match ch {
        '\u{0623}' | '\u{0625}' | '\u{0622}' | '\u{0671}' => '\u{0627}', // أ إ آ ٱ -> ا
        '\u{0649}' | '\u{0626}' => '\u{064A}',                         // ى ئ -> ي
        '\u{0624}' => '\u{0648}',                                      // ؤ -> و
        '\u{0629}' => '\u{0647}',                                      // ة -> ه
        other => other,
    }
}

/// Equivalent of the Python `_search_key(text)` body.
///
/// `text` is the already-stringified value (the caller reproduces
/// `str(text or "")` before calling this function).
pub fn search_key(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut started = false;
    let mut pending_space = false;

    // Full Unicode case folding followed by NFKD decomposition, streamed
    // without materializing intermediate strings.
    for ch in text.chars().default_case_fold().nfkd() {
        if canonical_combining_class(ch) != 0 {
            continue;
        }
        if ('\u{064b}'..='\u{065f}').contains(&ch) {
            continue;
        }
        if ch == '\u{0640}' {
            continue;
        }
        let mapped = map_arabic(ch);
        if is_python_space(mapped) {
            if started {
                pending_space = true;
            }
            continue;
        }
        if pending_space {
            out.push(' ');
            pending_space = false;
        }
        started = true;
        out.push(mapped);
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn basic_arabic_normalization() {
        assert_eq!(
            search_key("  \u{0627}\u{0644}\u{0645}\u{064f}\u{062d}\u{064e}\u{0627}\u{0633}\u{064e}\u{0628}\u{064e}\u{0629}\u{064f} \u{0661}\u{0662}\u{0663} \u{0640}\u{0640} Hello  "),
            "\u{0627}\u{0644}\u{0645}\u{062d}\u{0627}\u{0633}\u{0628}\u{0647} \u{0661}\u{0662}\u{0663} hello"
        );
    }

    #[test]
    fn arabic_letters_and_tatweel() {
        assert_eq!(search_key("\u{0623}\u{0625}\u{0622}\u{0671}"), "\u{0627}\u{0627}\u{0627}\u{0627}");
        assert_eq!(search_key("\u{0649}\u{0626}\u{0624}\u{0629}"), "\u{064a}\u{064a}\u{0648}\u{0647}");
        assert_eq!(search_key("a\u{0640}b"), "ab");
        assert_eq!(search_key("\u{064b}\u{065f}\u{0660}"), "\u{0660}");
    }

    #[test]
    fn casefold_and_compatibility_decomposition() {
        assert_eq!(search_key("Stra\u{00df}e"), "strasse");
        assert_eq!(search_key("\u{1e9e}"), "ss");
        assert_eq!(search_key("\u{0130}"), "i");
        assert_eq!(search_key("\u{fb01}le"), "file");
        assert_eq!(search_key("\u{ff21}\u{ff22}\u{ff23}"), "abc");
        assert_eq!(search_key("\u{2460}\u{2461}"), "12");
        assert_eq!(search_key("\u{03a3}\u{03c2}\u{03c3}"), "\u{03c3}\u{03c3}\u{03c3}");
    }

    #[test]
    fn whitespace_matches_python_split() {
        assert_eq!(search_key("  a\t\nb\u{00a0}\u{2003}c  "), "a b c");
        assert_eq!(search_key("\u{001c}a\u{001d}\u{001e}b\u{001f}"), "a b");
        assert_eq!(search_key(" \t\r\n\u{001c} "), "");
        assert_eq!(search_key("a\u{2028}b\u{2029}c"), "a b c");
    }

    #[test]
    fn empty_and_combining_removed() {
        assert_eq!(search_key(""), "");
        assert_eq!(search_key("q\u{0301}\u{0327}"), "q");
        assert_eq!(search_key("Cafe\u{0301}"), "cafe");
    }
}
