//! Port of `ajoubi/pdf_ops.py::normalize_digits` and `::parse_ranges`.
//!
//! Semantics mirror the Python implementation exactly:
//! * Arabic-Indic (U+0660..U+0669) and Extended Arabic-Indic/Persian
//!   (U+06F0..U+06F9) digits are mapped to ASCII digits.
//! * `parse_ranges` removes ASCII spaces, maps the Arabic comma U+060C to
//!   `,`, then parses 1-based page numbers / `a-b` groups into 0-based
//!   index lists.
//! * Errors map to Python `ValueError` messages `"empty"`,
//!   `"empty part"` and `"range"`; a malformed integer keeps the original
//!   text so the caller can reproduce Python's `int()` error message.

use std::fmt;

/// Error cases of [`parse_ranges`], in the same evaluation order as the
/// Python reference.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum RangeError {
    /// `ValueError("empty")`
    Empty,
    /// `ValueError("empty part")`
    EmptyPart,
    /// `ValueError("range")`
    Range,
    /// `int(part)` failed for the given (trimmed) piece text.
    InvalidInt(String),
}

impl fmt::Display for RangeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            RangeError::Empty => f.write_str("empty"),
            RangeError::EmptyPart => f.write_str("empty part"),
            RangeError::Range => f.write_str("range"),
            RangeError::InvalidInt(text) => write!(f, "invalid int: {text}"),
        }
    }
}

impl std::error::Error for RangeError {}

/// Translate Arabic-Indic and Persian digits to ASCII, leaving every other
/// character unchanged. Equivalent to Python's `str.translate(_DIGITS)`.
pub fn normalize_digits(text: &str) -> String {
    text.chars()
        .map(|c| match c {
            '\u{0660}'..='\u{0669}' => {
                char::from_u32('0' as u32 + (c as u32 - 0x0660)).unwrap_or(c)
            }
            '\u{06F0}'..='\u{06F9}' => {
                char::from_u32('0' as u32 + (c as u32 - 0x06F0)).unwrap_or(c)
            }
            _ => c,
        })
        .collect()
}

/// A page-count / page-number value as parsed from text.
///
/// Python integers are unbounded; out-of-range magnitudes are kept as
/// sentinels because every oversized value is rejected by the subsequent
/// range check anyway.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ParsedInt {
    Value(i128),
    HugePositive,
    HugeNegative,
}

/// An index after subtracting 1 from a parsed 1-based page number.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Index {
    Value(i128),
    BelowZero,
    AboveRange,
}

fn subtract_one(value: ParsedInt) -> Index {
    match value {
        ParsedInt::HugePositive => Index::AboveRange,
        ParsedInt::HugeNegative => Index::BelowZero,
        ParsedInt::Value(v) => match v.checked_sub(1) {
            Some(n) => Index::Value(n),
            None => Index::BelowZero,
        },
    }
}

/// Characters stripped by Python's `int()` around a literal. Python treats
/// `\x1c`..`\x1f` as whitespace in addition to Unicode whitespace.
fn is_py_whitespace(c: char) -> bool {
    c.is_whitespace() || matches!(c, '\u{001c}'..='\u{001f}')
}

/// Parse a base-10 integer the way Python's `int(text)` does for the inputs
/// relevant here: surrounding whitespace, one optional `+`/`-` sign, ASCII
/// digits and single underscores between digits.
fn parse_int_literal(text: &str) -> Result<ParsedInt, ()> {
    let trimmed = text.trim_matches(is_py_whitespace);
    if trimmed.is_empty() {
        return Err(());
    }

    let mut chars = trimmed.chars().peekable();
    let mut negative = false;
    match chars.peek() {
        Some('+') => {
            chars.next();
        }
        Some('-') => {
            negative = true;
            chars.next();
        }
        _ => {}
    }

    let mut magnitude: u128 = 0;
    let mut overflow = false;
    let mut saw_digit = false;
    let mut prev_was_digit = false;

    while let Some(c) = chars.next() {
        if c == '_' {
            // Python only allows an underscore between two digits.
            let next_is_digit = matches!(chars.peek(), Some(n) if n.is_ascii_digit());
            if !prev_was_digit || !next_is_digit {
                return Err(());
            }
            prev_was_digit = false;
            continue;
        }
        let digit = match c.to_digit(10) {
            Some(d) if c.is_ascii_digit() => d,
            _ => return Err(()),
        };
        saw_digit = true;
        prev_was_digit = true;
        if !overflow {
            match magnitude
                .checked_mul(10)
                .and_then(|v| v.checked_add(digit as u128))
            {
                Some(v) => magnitude = v,
                None => overflow = true,
            }
        }
    }

    if !saw_digit {
        return Err(());
    }
    if overflow {
        return Ok(if negative {
            ParsedInt::HugeNegative
        } else {
            ParsedInt::HugePositive
        });
    }
    if negative {
        // i128::MAX + 1 is representable as i128::MIN, so compare via u128.
        if magnitude > (i128::MAX as u128) + 1 {
            return Ok(ParsedInt::HugeNegative);
        }
        if magnitude == (i128::MAX as u128) + 1 {
            return Ok(ParsedInt::Value(i128::MIN));
        }
        Ok(ParsedInt::Value(-(magnitude as i128)))
    } else {
        if magnitude > i128::MAX as u128 {
            return Ok(ParsedInt::HugePositive);
        }
        Ok(ParsedInt::Value(magnitude as i128))
    }
}

/// Parse a 1-based range expression such as `"1-3,5,8-10"` into 0-based
/// page-index groups. Mirrors `ajoubi.pdf_ops.parse_ranges` exactly.
pub fn parse_ranges(text: &str, page_count: i64) -> Result<Vec<Vec<i64>>, RangeError> {
    let normalized: String = normalize_digits(text)
        .chars()
        .filter(|&c| c != ' ')
        .map(|c| if c == '\u{060C}' { ',' } else { c })
        .collect();
    if normalized.is_empty() {
        return Err(RangeError::Empty);
    }

    let limit = page_count as i128;
    let mut groups: Vec<Vec<i64>> = Vec::new();

    for part in normalized.split(',') {
        if part.is_empty() {
            return Err(RangeError::EmptyPart);
        }
        if part.contains('-') {
            let pieces: Vec<&str> = part.split('-').collect();
            if pieces.len() != 2 {
                return Err(RangeError::Range);
            }
            let first = parse_int_literal(pieces[0])
                .map_err(|_| RangeError::InvalidInt(pieces[0].to_string()))?;
            let second = parse_int_literal(pieces[1])
                .map_err(|_| RangeError::InvalidInt(pieces[1].to_string()))?;
            // Python: a, b = int(pieces[0]) - 1, int(pieces[1]) - 1
            let a = subtract_one(first);
            let b = subtract_one(second);
            let (a, b) = match (a, b) {
                (Index::Value(a), Index::Value(b)) => (a, b),
                // a < 0, b < a, or b >= page_count for every sentinel case.
                _ => return Err(RangeError::Range),
            };
            if a < 0 || b < a || b >= limit {
                return Err(RangeError::Range);
            }
            let mut group = Vec::new();
            let mut current = a;
            while current <= b {
                group.push(current as i64);
                current += 1;
            }
            groups.push(group);
        } else {
            let parsed = parse_int_literal(part)
                .map_err(|_| RangeError::InvalidInt(part.to_string()))?;
            let n = match subtract_one(parsed) {
                Index::Value(n) => n,
                _ => return Err(RangeError::Range),
            };
            if n < 0 || n >= limit {
                return Err(RangeError::Range);
            }
            groups.push(vec![n as i64]);
        }
    }

    if groups.is_empty() {
        return Err(RangeError::Empty);
    }
    Ok(groups)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn normalize_maps_both_digit_blocks() {
        assert_eq!(
            normalize_digits("٠١٢٣٤٥٦٧٨٩"),
            "0123456789"
        );
        assert_eq!(
            normalize_digits("۰۱۲۳۴۵۶۷۸۹"),
            "0123456789"
        );
        assert_eq!(normalize_digits("Page ٣ of ٩"), "Page 3 of 9");
        assert_eq!(normalize_digits("abc"), "abc");
        assert_eq!(normalize_digits(""), "");
    }

    #[test]
    fn parses_single_and_multiple_groups() {
        assert_eq!(parse_ranges("1", 3), Ok(vec![vec![0]]));
        assert_eq!(
            parse_ranges("1-3,5,8-10", 10),
            Ok(vec![vec![0, 1, 2], vec![4], vec![7, 8, 9]])
        );
        assert_eq!(
            parse_ranges(" 1 - 2 , 2 ", 3),
            Ok(vec![vec![0, 1], vec![1]])
        );
    }

    #[test]
    fn accepts_arabic_digits_and_comma() {
        assert_eq!(
            parse_ranges("١-٣،٥", 5),
            Ok(vec![vec![0, 1, 2], vec![4]])
        );
        assert_eq!(
            parse_ranges("۱-۲،۲", 2),
            Ok(vec![vec![0, 1], vec![1]])
        );
    }

    #[test]
    fn empty_inputs() {
        assert_eq!(parse_ranges("", 3), Err(RangeError::Empty));
        assert_eq!(parse_ranges("   ", 3), Err(RangeError::Empty));
        assert_eq!(parse_ranges(",", 3), Err(RangeError::EmptyPart));
        assert_eq!(parse_ranges("1,", 3), Err(RangeError::EmptyPart));
        assert_eq!(parse_ranges("1,,2", 3), Err(RangeError::EmptyPart));
    }

    #[test]
    fn invalid_ranges() {
        assert_eq!(parse_ranges("5-1", 2), Err(RangeError::Range));
        assert_eq!(parse_ranges("0", 3), Err(RangeError::Range));
        assert_eq!(parse_ranges("0-2", 3), Err(RangeError::Range));
        assert_eq!(parse_ranges("1-4", 3), Err(RangeError::Range));
        assert_eq!(parse_ranges("4", 3), Err(RangeError::Range));
        assert_eq!(parse_ranges("1-2-3", 3), Err(RangeError::Range));
        assert_eq!(parse_ranges("1", 0), Err(RangeError::Range));
        assert_eq!(
            parse_ranges("99999999999999999999999999999999999999999", 3),
            Err(RangeError::Range)
        );
    }

    #[test]
    fn invalid_integers_report_piece() {
        assert_eq!(
            parse_ranges("abc", 3),
            Err(RangeError::InvalidInt("abc".to_string()))
        );
        assert_eq!(
            parse_ranges("1-", 3),
            Err(RangeError::InvalidInt("".to_string()))
        );
        assert_eq!(
            parse_ranges("-1", 3),
            Err(RangeError::InvalidInt("".to_string()))
        );
        assert_eq!(
            parse_ranges("1.5", 3),
            Err(RangeError::InvalidInt("1.5".to_string()))
        );
    }

    #[test]
    fn underscore_and_whitespace_ints_match_python() {
        assert_eq!(parse_ranges("1_0", 12), Ok(vec![vec![9]]));
        assert_eq!(
            parse_ranges("1_", 3),
            Err(RangeError::InvalidInt("1_".to_string()))
        );
        assert_eq!(
            parse_ranges("+2", 3),
            Ok(vec![vec![1]])
        );
        assert_eq!(
            parse_ranges("1\t", 3),
            Ok(vec![vec![0]])
        );
    }
}
