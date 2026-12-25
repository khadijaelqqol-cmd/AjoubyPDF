//! PyO3 bindings for the AjoubyPDF Rust core.
//!
//! Exposes the extension module `ajoubi._native` as a single abi3 (Python
//! 3.8+) cdylib. The Python implementations in `ajoubi/pdf_ops.py`,
//! `ajoubi/library.py` and `ajoubi/proc_tasks.py` stay as the fallback.

use std::panic::{catch_unwind, AssertUnwindSafe};
use std::sync::OnceLock;

use ajouby_core::RangeError;
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyModule, PyString, PyStringMethods};

fn py_text(obj: &Bound<'_, PyAny>) -> PyResult<String> {
    // Python reference calls str(text) before translating digits.
    Ok(obj.str()?.to_string_lossy().into_owned())
}

/// Exact Python equivalent of `str(text).translate(_DIGITS)`.
///
/// Returns None when the stringified value contains lone surrogates (not
/// valid UTF-8) so the Python wrapper can use its own implementation.
#[pyfunction]
fn normalize_digits(text: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    let value = text.str()?;
    let Some(raw) = value.to_cow().ok() else {
        return Ok(None);
    };
    match catch_unwind(AssertUnwindSafe(|| ajouby_core::normalize_digits(&raw))) {
        Ok(result) => Ok(Some(result)),
        Err(_) => Err(PyRuntimeError::new_err("normalize_digits panicked in native code")),
    }
}

/// Reproduce Python's own `int(part)` ValueError message for malformed
/// integers. The native parser has already determined that the literal is
/// not a supported base-10 integer; calling `int` here is error-path only
/// and guarantees the exact Python exception type and message.
fn int_error(py: Python<'_>, part: &str) -> PyErr {
    match py
        .import("builtins")
        .and_then(|builtins| builtins.getattr("int"))
        .and_then(|int_type| int_type.call1((part,)))
    {
        Err(err) => err,
        // Unreachable for literals the Rust parser rejected (it accepts the
        // same ASCII/whitespace/underscore forms plus Arabic/Persian digits
        // already normalized by the caller). Keep a safe fallback anyway.
        Ok(_) => PyValueError::new_err("range"),
    }
}

/// Equivalent of `ajoubi.pdf_ops.parse_ranges(text, page_count)`.
#[pyfunction]
fn parse_ranges(
    py: Python<'_>,
    text: &Bound<'_, PyAny>,
    page_count: i64,
) -> PyResult<Vec<Vec<i64>>> {
    let value = py_text(text)?;
    let result = catch_unwind(AssertUnwindSafe(|| {
        ajouby_core::parse_ranges(&value, page_count)
    }));
    match result {
        Ok(Ok(groups)) => Ok(groups),
        Ok(Err(RangeError::Empty)) => Err(PyValueError::new_err("empty")),
        Ok(Err(RangeError::EmptyPart)) => Err(PyValueError::new_err("empty part")),
        Ok(Err(RangeError::Range)) => Err(PyValueError::new_err("range")),
        Ok(Err(RangeError::InvalidInt(part))) => Err(int_error(py, &part)),
        Err(_) => Err(PyRuntimeError::new_err("parse_ranges panicked in native code")),
    }
}

static UNICODE_TABLES_MATCH: OnceLock<bool> = OnceLock::new();

/// The Rust tables target a specific Unicode version; Python's
/// `unicodedata` tables are tied to the running interpreter. Only use the
/// native implementation when both agree, otherwise return None so the
/// Python fallback handles the call with its own tables.
fn unicode_tables_match(py: Python<'_>) -> bool {
    *UNICODE_TABLES_MATCH.get_or_init(|| {
        py.import("unicodedata")
            .and_then(|module| module.getattr("unidata_version"))
            .and_then(|value| value.extract::<String>())
            .map(|version| version == ajouby_core::UNICODE_VERSION)
            .unwrap_or(false)
    })
}

/// Equivalent of the Python `_search_key(text)` body, or None when the
/// caller must fall back to Python.
///
/// Returns None when:
/// * the interpreter's Unicode tables differ from the native tables;
/// * the stringified value contains lone surrogates (not valid UTF-8).
#[pyfunction]
fn search_key(py: Python<'_>, text: &Bound<'_, PyAny>) -> PyResult<Option<String>> {
    // Python reference evaluates `text or ""` before `str(...)`.
    let value: Bound<'_, PyAny> = if text.is_truthy()? {
        text.str()?.into_any()
    } else {
        PyString::new(py, "").into_any()
    };
    let Some(raw) = value.cast::<PyString>().ok().and_then(|s| s.to_cow().ok()) else {
        // Not representable as UTF-8 (e.g. lone surrogates): use Python.
        return Ok(None);
    };
    if !unicode_tables_match(py) {
        return Ok(None);
    }
    match catch_unwind(AssertUnwindSafe(|| ajouby_core::search_key(&raw))) {
        Ok(result) => Ok(Some(result)),
        Err(_) => Err(PyRuntimeError::new_err("search_key panicked in native code")),
    }
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(normalize_digits, m)?)?;
    m.add_function(wrap_pyfunction!(parse_ranges, m)?)?;
    m.add_function(wrap_pyfunction!(search_key, m)?)?;
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add("__unicode_version__", ajouby_core::UNICODE_VERSION)?;
    Ok(())
}
