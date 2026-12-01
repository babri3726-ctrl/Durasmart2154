import 'package:flutter/material.dart';

/// Typed snapshot & item models for Stock Inventory.
class MetalStockItem {
  const MetalStockItem({
    required this.company,
    required this.label,
    required this.spec,
    required this.categoryKey,
    required this.quantityKg,
  });

  final String company;
  final String label;
  final String spec;
  final String categoryKey;
  final double quantityKg;

  double get quantityMt => quantityKg / 1000.0;

  String get displayTitle => label.isNotEmpty ? label : spec;

  factory MetalStockItem.fromJson(Map<String, dynamic> json) {
    final rawQty = json['quantity']?.toString() ?? '0';
    final qty = double.tryParse(rawQty.replaceAll(',', '')) ?? 0.0;
    return MetalStockItem(
      company: (json['company'] ?? 'STEEL').toString().trim(),
      label: (json['label'] ?? '').toString().trim(),
      spec: (json['spec'] ?? '').toString().trim(),
      categoryKey: (json['categoryKey'] ?? 'steel-coil').toString().trim(),
      quantityKg: qty,
    );
  }
}

class UpvcStockRow {
  const UpvcStockRow({
    required this.colour,
    required this.lengthFt,
    required this.label,
    required this.pieces,
    required this.footage,
    required this.stockType,
  });

  final String colour;
  final String lengthFt;
  final String label;
  final int pieces;
  final double footage;
  final String stockType;

  double get numericLengthFt => double.tryParse(lengthFt) ?? 0.0;

  factory UpvcStockRow.fromJson(Map<String, dynamic> json) {
    final color = (json['colour'] ?? '').toString().trim().toUpperCase();
    final len = (json['lengthFt'] ?? '').toString().trim();
    final rawPcs = json['pieces']?.toString() ?? '0';
    final rawFt = json['footage']?.toString() ?? '0';
    return UpvcStockRow(
      colour: color,
      lengthFt: len,
      label: (json['label'] ?? 'UPVC $color ${len}ft').toString().trim(),
      pieces: int.tryParse(rawPcs.replaceAll(',', '')) ??
          (double.tryParse(rawPcs.replaceAll(',', ''))?.round() ?? 0),
      footage: double.tryParse(rawFt.replaceAll(',', '')) ?? 0.0,
      stockType: (json['stockType'] ?? 'new').toString().trim().toLowerCase(),
    );
  }
}

class AccessoryItem {
  const AccessoryItem({
    required this.label,
    required this.group,
    required this.pieces,
  });

  final String label;
  final String group;
  final int pieces;

  factory AccessoryItem.fromJson(Map<String, dynamic> json) {
    final lbl = (json['label'] ?? '').toString().trim();
    final src = (json['sourceLabel'] ?? lbl).toString().toUpperCase();
    String grp = 'OTHER';
    if (src.contains('HIRA RIDGE')) {
      grp = 'HIRA RIDGE';
    } else if (src.contains('RIDGE')) {
      grp = 'RIDGE';
    } else if (src.contains('JHALLAR')) {
      grp = 'JHALLAR';
    } else if (src.contains('CAPS')) {
      grp = 'CAPS';
    }
    final qty = int.tryParse((json['quantity'] ?? '0').toString()) ?? 0;
    return AccessoryItem(label: lbl, group: grp, pieces: qty);
  }
}

class StockSnapshot {
  const StockSnapshot({
    this.filename = '1-8-26.xlsx',
    this.syncedAt = '',
    this.itemCount = 0,
    this.sheetsRead = const ['TOTAL STOCK', 'UPVC TOTAL STOCK', 'UPVC ITEM'],
    this.totalMetalKg = 0.0,
    this.metalItemCount = 0,
    this.upvcPieces = 0,
    this.upvcFootage = 0.0,
    this.upvcItemCount = 0,
    this.steelCoils = const [],
    this.profileKanda = const [],
    this.gpSheets = const [],
    this.upvcRows = const [],
    this.accessories = const [],
  });

  final String filename;
  final String syncedAt;
  final int itemCount;
  final List<String> sheetsRead;
  final double totalMetalKg;
  final int metalItemCount;
  final int upvcPieces;
  final double upvcFootage;
  final int upvcItemCount;
  final List<MetalStockItem> steelCoils;
  final List<MetalStockItem> profileKanda;
  final List<MetalStockItem> gpSheets;
  final List<UpvcStockRow> upvcRows;
  final List<AccessoryItem> accessories;

  List<MetalStockItem> get allMetalItems => [
        ...steelCoils,
        ...profileKanda,
        ...gpSheets,
      ];

  double get totalMetalMt => totalMetalKg / 1000.0;

  int get ridgePieces => _sumGroup('RIDGE');
  int get jhallarPieces => _sumGroup('JHALLAR');
  int get capsPieces => _sumGroup('CAPS');
  int get hiraRidgePieces => _sumGroup('HIRA RIDGE');
  int get totalAccessoryPieces =>
      ridgePieces + jhallarPieces + capsPieces + hiraRidgePieces;

  int _sumGroup(String grp) => accessories
      .where((a) => a.group == grp)
      .fold<int>(0, (sum, a) => sum + a.pieces);

  factory StockSnapshot.fromResponses(
    Map<String, dynamic>? summary,
    List<Map<String, dynamic>>? upvcRaw,
  ) {
    String filename = '1-8-26.xlsx';
    String syncedAt = '';
    int itemCount = 0;
    List<String> sheetsRead = ['TOTAL STOCK', 'UPVC TOTAL STOCK', 'UPVC ITEM'];
    double totalMetalKg = 0.0;
    int metalItemCount = 0;
    int upvcPieces = 0;
    double upvcFootage = 0.0;
    int upvcItemCount = 0;
    final steelCoils = <MetalStockItem>[];
    final profileKanda = <MetalStockItem>[];
    final gpSheets = <MetalStockItem>[];
    final accessories = <AccessoryItem>[];

    if (summary != null) {
      final snap = summary['snapshot'];
      if (snap is Map) {
        filename = snap['filename']?.toString() ?? filename;
        syncedAt = snap['appliedAt']?.toString() ?? '';
        itemCount = (snap['itemCount'] as num?)?.toInt() ?? 0;
        if (snap['sheetsRead'] is List) {
          sheetsRead = (snap['sheetsRead'] as List)
              .map((e) => e.toString())
              .toList();
        }
      }

      final categories = summary['categories'];
      if (categories is List) {
        for (final cat in categories) {
          if (cat is! Map) continue;
          final key = cat['key']?.toString();
          if (key == 'steel-coil') {
            totalMetalKg =
                double.tryParse(cat['quantity']?.toString() ?? '0') ?? 0.0;
            metalItemCount = (cat['figureCount'] as num?)?.toInt() ?? 0;
          } else if (key == 'upvc-roofing') {
            upvcPieces =
                int.tryParse(cat['pieces']?.toString() ?? '0') ?? 0;
            upvcFootage =
                double.tryParse(cat['footage']?.toString() ?? '0') ?? 0.0;
            upvcItemCount = (cat['figureCount'] as num?)?.toInt() ?? 0;
          }
        }
      }

      final materials = summary['materials'];
      if (materials is List) {
        for (final raw in materials) {
          if (raw is! Map) continue;
          final m = Map<String, dynamic>.from(raw);
          final catKey = m['categoryKey']?.toString() ?? '';
          if (catKey == 'steel-coil') {
            steelCoils.add(MetalStockItem.fromJson(m));
          } else if (catKey == 'profile-kanda') {
            profileKanda.add(MetalStockItem.fromJson(m));
          } else if (catKey == 'gp-sheet') {
            gpSheets.add(MetalStockItem.fromJson(m));
          } else if (catKey == 'upvc-item' || catKey == 'upvc-accessories') {
            accessories.add(AccessoryItem.fromJson(m));
          }
        }
      }

      if (metalItemCount == 0) {
        metalItemCount =
            steelCoils.length + profileKanda.length + gpSheets.length;
      }
      if (totalMetalKg == 0 && steelCoils.isNotEmpty) {
        totalMetalKg = steelCoils.fold(0.0, (s, e) => s + e.quantityKg);
      }
    }

    final upvcRows = (upvcRaw ?? []).map(UpvcStockRow.fromJson).toList();
    if (upvcItemCount == 0 && upvcRows.isNotEmpty) {
      upvcItemCount = upvcRows.length;
    }

    return StockSnapshot(
      filename: filename,
      syncedAt: syncedAt,
      itemCount: itemCount,
      sheetsRead: sheetsRead,
      totalMetalKg: totalMetalKg,
      metalItemCount: metalItemCount,
      upvcPieces: upvcPieces,
      upvcFootage: upvcFootage,
      upvcItemCount: upvcItemCount,
      steelCoils: steelCoils,
      profileKanda: profileKanda,
      gpSheets: gpSheets,
      upvcRows: upvcRows,
      accessories: accessories,
    );
  }
}

/// Formats an integer with comma grouping (e.g. 1444769 -> 1,444,769).
String formatStockInt(num value) {
  final rounded = value.round();
  final sign = rounded < 0 ? '-' : '';
  final digits = rounded.abs().toString();
  final buf = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) {
      buf.write(',');
    }
    buf.write(digits[i]);
  }
  return '$sign${buf.toString()}';
}

/// Formats kg as metric tons (e.g. 1444769 kg -> 1,444.77 MT).
String formatStockMt(double kg, {int decimals = 2}) {
  final mt = kg / 1000.0;
  final fixed = mt.toStringAsFixed(decimals);
  final parts = fixed.split('.');
  final intPart = formatStockInt(int.tryParse(parts[0]) ?? 0);
  return parts.length > 1 ? '$intPart.${parts[1]} MT' : '$intPart MT';
}

/// Formats kg with comma grouping and 0-decimal or 2-decimal precision.
String formatStockKg(double kg) => '${formatStockInt(kg)} kg';

/// Brand accent color for steel/metal companies.
Color metalCompanyColor(String company, String categoryKey) {
  final c = company.toUpperCase();
  if (c.contains('JSW')) return const Color(0xFF7C3AED);
  if (c.contains('KAM')) return const Color(0xFFEA580C);
  if (c.contains('APL')) return const Color(0xFF0D9488);
  if (categoryKey == 'profile-kanda') return const Color(0xFFD97706);
  if (categoryKey == 'gp-sheet') return const Color(0xFF4F46E5);
  return const Color(0xFF2563EB);
}

/// Swatch color for UPVC sheet colours.
Color upvcSwatchColor(String colour) {
  switch (colour.toUpperCase()) {
    case 'BLUE':
      return const Color(0xFF2563EB);
    case 'RED':
      return const Color(0xFFDC2626);
    case 'BROWN':
      return const Color(0xFF78350F);
    case 'GREEN':
      return const Color(0xFF16A34A);
    case 'WHITE':
      return const Color(0xFF94A3B8);
    case 'GREY':
      return const Color(0xFF475569);
    case 'ORANGE':
      return const Color(0xFFEA580C);
    default:
      return const Color(0xFF64748B);
  }
}
