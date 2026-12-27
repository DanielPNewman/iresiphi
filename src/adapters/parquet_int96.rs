//! Check the 96-bit timestamps that old programs write to Parquet files. Such a timestamp has a
//! day and the nanoseconds in it, and the Parquet reader turns it into one number of 64 bits.
//! That number has room for the years 1677 to 2262 only when it counts nanoseconds, and the
//! reader lets any other year come out as a wrong one, so this looks at the values first.
use super::{check_cancel, columnar::invalid, err};
use crate::model::*;
use arrow_schema::{DataType, Field, TimeUnit};
use bytes::Bytes;
use parquet::basic::Type as Physical;
use parquet::column::reader::{ColumnReader, get_column_reader};
use parquet::data_type::Int96;
use parquet::file::metadata::RowGroupMetaData;
use parquet::file::serialized_reader::SerializedPageReader;
use std::sync::{Arc, atomic::AtomicBool};

/// How many values are decoded at a time.
const VALUES: usize = 8 << 10;
const EPOCH_JULIAN_DAY: i128 = 2_440_588;
const NANOS_OF_DAY: i128 = 86_400_000_000_000;

/// Fail when column number `leaf` of a row group has a timestamp that `field`, the Arrow
/// column it is read into, cannot hold. Other columns pass without being read.
pub(super) fn check_int96(
    file: &Bytes,
    group: &RowGroupMetaData,
    leaf: usize,
    field: &Field,
    cancel: &AtomicBool,
) -> Result<()> {
    let chunk = group.column(leaf);
    let column = chunk.column_descr_ptr();
    // Values inside others cannot be projected.
    if column.physical_type() != Physical::INT96 || column.path().parts().len() > 1 {
        return Ok(());
    }
    let nanos_of_unit = match field.data_type() {
        DataType::Timestamp(TimeUnit::Second, _) => 1_000_000_000,
        DataType::Timestamp(TimeUnit::Millisecond, _) => 1_000_000,
        DataType::Timestamp(TimeUnit::Microsecond, _) => 1_000,
        DataType::Timestamp(TimeUnit::Nanosecond, _) => 1,
        _ => return Ok(()),
    };
    let broken = |_| invalid(Adapter::Parquet);
    let rows = usize::try_from(group.num_rows()).map_err(|_| invalid(Adapter::Parquet))?;
    let pages = SerializedPageReader::new(Arc::new(file.clone()), chunk, rows, None);
    let ColumnReader::Int96ColumnReader(mut reader) =
        get_column_reader(column, Box::new(pages.map_err(broken)?))
    else {
        return Err(invalid(Adapter::Parquet));
    };
    let (mut values, mut levels) = (Vec::<Int96>::new(), Vec::new());
    loop {
        check_cancel(cancel)?;
        values.clear();
        levels.clear();
        let read = reader.read_records(VALUES, Some(&mut levels), None, &mut values);
        if read.map_err(broken)?.0 == 0 {
            return Ok(());
        }
        if !values.iter().all(|value| fits(value, nanos_of_unit)) {
            return Err(too_far(field.name()));
        }
    }
}

fn fits(value: &Int96, nanos_of_unit: i128) -> bool {
    let [low, high, day] = value.data() else {
        return false;
    };
    let nanos = (i128::from(*high) << 32) + i128::from(*low);
    let days = i128::from(*day as i32) - EPOCH_JULIAN_DAY;
    i64::try_from((days * NANOS_OF_DAY + nanos) / nanos_of_unit).is_ok()
}

fn too_far(column: &str) -> Error {
    err(
        "INVALID_TIMESTAMP",
        format!(
            "column {column} has an INT96 timestamp outside the years 1677 to 2262, which cannot be read exactly"
        ),
    )
    .with_remediation(
        "Write the column with 64-bit timestamps in microseconds. In Spark, set spark.sql.parquet.outputTimestampType to TIMESTAMP_MICROS before writing the file.",
    )
}
