#include <optional>
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/DynamicExtent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

extern "C" const char clang_analyzerAPIVersionString[];

class MemcpySrcOverreadChecker : public Checker<check::PreCall>
{
    mutable std::unique_ptr<BugType> BT;

public:
    void checkPreCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!Call.isGlobalCFunction("memcpy"))
            return;

        SVal LenV = Call.getArgSVal(2);
        const MemRegion *SrcReg = Call.getArgSVal(1).getAsRegion();
        if (!SrcReg)
            return;

        SValBuilder &SVB = C.getSValBuilder();
        ProgramStateRef St = C.getState();
        DefinedOrUnknownSVal SrcExtent =
            getDynamicExtent(St, SrcReg, SVB);

        if (SrcExtent.isUnknownOrUndef())
            return;

        SVal Gt =
            SVB.evalBinOp(St, BO_GT, LenV, SrcExtent, SVB.getConditionType());

        std::optional<DefinedOrUnknownSVal> GtOpt =
            Gt.getAs<DefinedOrUnknownSVal>();
        if (!GtOpt)
            return;

        ProgramStateRef StGt = St->assume(*GtOpt, true);

        if (!StGt)
            return;

        if (!BT)
            BT = std::make_unique<BugType>(this,
                                           "memcpy reads past source", "Buffer Error");

        ExplodedNode *N = C.generateNonFatalErrorNode(StGt);
        if (!N)
            return;

        auto R = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "Length argument may exceed available bytes in source buffer", N);
        R->addRange(Call.getArgExpr(2)->getSourceRange());
        C.emitReport(std::move(R));
    }
};

extern "C" void registerMemcpyChecker(CheckerRegistry &registry)
{
    registry.addChecker<MemcpySrcOverreadChecker>(
        "fuzzer.MemcpySrcOverread",
        "Detect memcpy where len > size(src)", "");
}
