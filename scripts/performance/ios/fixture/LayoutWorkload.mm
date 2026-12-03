#import "LayoutWorkload.h"
#include <NitroLayout/Layout.h>
#include <array>

static constexpr NSUInteger RowCount = 32;
static constexpr NSUInteger ColumnCount = 8;
static constexpr NSUInteger LeafCount = RowCount * ColumnCount;
static constexpr CGFloat RowHeight = 16;
static constexpr CGFloat TreeWidth = 320;

@interface LayoutItem : UIView
@property(nonatomic) NSUInteger applications;
@end
@implementation LayoutItem
@end

static void applyFrame(void *context, float x, float y, float width, float height) {
  LayoutItem *view = (__bridge LayoutItem *)context;
  view.frame = CGRectMake(x, y, width, height);
  view.applications += 1;
}

@implementation LayoutWorkload {
  NLNodeRef _root;
  std::array<NLNodeRef, RowCount> _rows;
  std::array<NLNodeRef, LeafCount> _leaves;
  NSArray<LayoutItem *> *_rowViews;
  NSArray<LayoutItem *> *_leafViews;
}

- (instancetype)initWithContainer:(UIView *)container {
  self = [super init];
  if (self) {
    _root = NLCreate(1);
    NLSetFlexDirection(_root, NLColumn);
    NSMutableArray *rowViews = [NSMutableArray arrayWithCapacity:RowCount];
    NSMutableArray *leafViews = [NSMutableArray arrayWithCapacity:LeafCount];
    for (NSUInteger row = 0; row < RowCount; row++) {
      NLNodeRef rowNode = NLCreate(1);
      _rows[row] = rowNode;
      NLSetFlexDirection(rowNode, NLRow);
      NLSetHeight(rowNode, RowHeight, NLPoint);
      NLAppendChild(_root, rowNode);
      LayoutItem *rowView = [LayoutItem new];
      [container addSubview:rowView];
      [rowViews addObject:rowView];
      NLSetFrameCallback(rowNode, (__bridge void *)rowView, applyFrame);
      for (NSUInteger column = 0; column < ColumnCount; column++) {
        NLNodeRef leaf = NLCreate(1);
        _leaves[row * ColumnCount + column] = leaf;
        NLAppendChild(rowNode, leaf);
        LayoutItem *view = [LayoutItem new];
        [rowView addSubview:view];
        [leafViews addObject:view];
        NLSetFrameCallback(leaf, (__bridge void *)view, applyFrame);
      }
    }
    _rowViews = rowViews;
    _leafViews = leafViews;
  }
  return self;
}

- (void)dealloc {
  for (auto leaf : _leaves) NLDestroy(leaf);
  for (auto row : _rows) NLDestroy(row);
  NLDestroy(_root);
}

- (void)runIterations:(NSUInteger)iterations {
  for (NSUInteger i = 0; i < iterations; i++) {
    const float width = i % 2 == 0 ? 24 : 32;
    for (auto leaf : _leaves) NLSetWidth(leaf, width, NLPoint);
    NLSolve(_root, TreeWidth, RowCount * RowHeight);
    NLApplyLayout(_root);
  }
}

- (NSUInteger)leafCount {
  return LeafCount;
}

- (NSUInteger)appliedLeafFrames {
  NSUInteger count = 0;
  for (LayoutItem *view in _leafViews) count += view.applications;
  return count;
}

- (BOOL)hasExpectedFrames {
  for (NSUInteger row = 0; row < RowCount; row++) {
    const CGRect expectedRow = CGRectMake(0, row * RowHeight, TreeWidth, RowHeight);
    if (!CGRectEqualToRect(_rowViews[row].frame, expectedRow)) return NO;
    for (NSUInteger col = 0; col < ColumnCount; col++) {
      const CGRect expectedLeaf = CGRectMake(col * 32, 0, 32, RowHeight);
      LayoutItem *leaf = _leafViews[row * ColumnCount + col];
      if (!CGRectEqualToRect(leaf.frame, expectedLeaf)) return NO;
    }
  }
  return YES;
}
@end
