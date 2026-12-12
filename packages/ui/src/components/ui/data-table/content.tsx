import { flexRender, type Row, type RowData, type Table as TableModel } from "@tanstack/react-table";
import type { ComponentProps, ReactNode } from "react";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "../table";

declare module "@tanstack/react-table" {
  interface ColumnMeta<TData extends RowData, TValue> {
    tableHeader?: ComponentProps<"th">;
    tableCell?: { className?: string; rowHeader?: boolean };
  }
}

export function DataTableContent<TData>({
  table,
  rows = table.getRowModel().rows,
  caption,
  headerClassName,
  bodyClassName,
  rowClassName,
  containerClassName,
  empty,
}: {
  table: TableModel<TData>;
  rows?: Row<TData>[];
  caption?: string;
  headerClassName?: string;
  bodyClassName?: string;
  rowClassName?: string;
  containerClassName?: string;
  empty?: ReactNode;
}) {
  return (
    <Table containerClassName={containerClassName}>
      {caption && <TableCaption className="sr-only">{caption}</TableCaption>}
      <TableHeader className={headerClassName}>
        {table.getHeaderGroups().map((group) => (
          <TableRow key={group.id}>
            {group.headers.map((header) => (
              <TableHead key={header.id} {...header.column.columnDef.meta?.tableHeader}>
                {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
              </TableHead>
            ))}
          </TableRow>
        ))}
      </TableHeader>
      <TableBody className={bodyClassName}>
        {rows.length
          ? rows.map((row) => (
              <TableRow key={row.id} className={rowClassName} data-state={row.getIsSelected() && "selected"}>
                {row.getVisibleCells().map((cell) => {
                  const presentation = cell.column.columnDef.meta?.tableCell;
                  const content = flexRender(cell.column.columnDef.cell, cell.getContext());
                  return presentation?.rowHeader ? (
                    <TableHead key={cell.id} scope="row" className={presentation.className}>
                      {content}
                    </TableHead>
                  ) : (
                    <TableCell key={cell.id} className={presentation?.className}>
                      {content}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))
          : empty}
      </TableBody>
    </Table>
  );
}
