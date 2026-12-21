use pyo3::prelude::*;

/// Python bindings for `sedrix-core`, exposed as `sedrix._sedrix`.
#[pymodule]
mod _sedrix {
    use pyo3::exceptions::PyOverflowError;
    use pyo3::prelude::*;

    /// Add two unsigned 64-bit integers, raising `OverflowError` on overflow.
    #[pyfunction]
    fn add(left: u64, right: u64) -> PyResult<u64> {
        sedrix_core::add(left, right)
            .ok_or_else(|| PyOverflowError::new_err("addition overflows u64"))
    }
}
