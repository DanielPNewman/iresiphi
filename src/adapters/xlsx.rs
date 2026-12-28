//! What the readers of workbooks share: how columns are named, and what an error of Calamine
//! says.
use super::{err, xlsx_package::xlsx_xml_error};
use crate::model::Error;

/// The address of the cells of a column, up to the number of their row.
pub(super) fn column_label(sheet: &str, index: u32) -> String {
    format!("{sheet}!{}", column_letters(index))
}

/// Letters of the zero-based column, as in `AB`.
pub(super) fn column_letters(mut col: u32) -> String {
    let mut label = String::new();
    loop {
        label.insert(0, (b'A' + (col % 26) as u8) as char);
        if col < 26 {
            break;
        }
        col = col / 26 - 1;
    }
    label
}

pub(super) fn cell_address((row, column): (u32, u32)) -> String {
    format!("{}{}", column_letters(column), u64::from(row) + 1)
}

pub(super) fn range_address(area: &calamine::Dimensions) -> String {
    format!("{}:{}", cell_address(area.start), cell_address(area.end))
}

pub(super) fn xlsx_reader_error(error: calamine::XlsxError) -> Error {
    use calamine::XlsxError;
    match error {
        XlsxError::CellError(_) => err("INVALID_XLSX", "unsupported cell error value"),
        XlsxError::Unrecognized {
            typ: "boolean cell value",
            ..
        } => err("INVALID_XLSX", "unrecognized boolean cell value"),
        XlsxError::Xml(error) => xlsx_xml_error(error),
        _ => err("INVALID_XLSX", error.to_string()),
    }
}
