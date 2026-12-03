#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

@interface LayoutWorkload : NSObject
- (instancetype)initWithContainer:(UIView *)container;
- (void)runIterations:(NSUInteger)iterations;
@property(nonatomic, readonly) NSUInteger leafCount;
@property(nonatomic, readonly) NSUInteger appliedLeafFrames;
@property(nonatomic, readonly) BOOL hasExpectedFrames;
@end

NS_ASSUME_NONNULL_END
