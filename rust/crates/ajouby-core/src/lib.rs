//! Pure-Rust core for AjoubyPDF.
//!
//! This crate has no Python and no PDF-engine dependencies so it can be
//! unit-tested with plain `cargo test`.

pub mod ranges;
pub mod search;

pub use ranges::{normalize_digits, parse_ranges, RangeError};
pub use search::{search_key, UNICODE_VERSION};
