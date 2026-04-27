#include <optional>
#include "clang/AST/Expr.h"
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/DynamicExtent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

extern "C" const char clang_analyzerAPIVersionString[];

static DefinedSVal makeSizeVal(uint64_t Bytes, SValBuilder &SVB)
{
    return SVB.makeIntVal(Bytes, SVB.getConditionType());
}

class InputOverreadChecker : public Checker<check::Location>
{
    mutable std::unique_ptr<BugType> BT;

public:
    void checkLocation(SVal Loc, bool IsLoad,
                       const Stmt *S, CheckerContext &C) const
    {
        if (!IsLoad)
            return;

        const MemRegion *R = Loc.getAsRegion();
        if (!R)
            return;

        ProgramStateRef St = C.getState();
        SValBuilder &SVB = C.getSValBuilder();

        DefinedOrUnknownSVal Extent = getDynamicExtent(St, R, SVB);
        if (Extent.isUnknownOrUndef())
            return;

        const Expr *E = dyn_cast<Expr>(S);
        if (!E)
            return;

        QualType Ty = E->getType();
        if (Ty->isIncompleteType() || Ty->isFunctionType())
            return;

        uint64_t Bits = C.getASTContext().getTypeSize(Ty);
        if (Bits == 0)
            return;

        uint64_t ByteWidth = Bits / 8;
        if (ByteWidth == 0)
            return;

        DefinedSVal AccessWidth = makeSizeVal(ByteWidth, SVB);

        SVal Gt = SVB.evalBinOp(St, BO_GT,
                                AccessWidth, Extent,
                                SVB.getConditionType());

        auto MaybeDef = Gt.getAs<DefinedOrUnknownSVal>();
        if (!MaybeDef)
            return;

        ProgramStateRef StGt = St->assume(*MaybeDef, true);
        if (!StGt)
            return;

        if (!BT)
            BT = std::make_unique<BugType>(
                this, "Read past buffer", "Buffer Error");

        ExplodedNode *N = C.generateNonFatalErrorNode(StGt);
        if (!N)
            return;

        auto Rpt = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "Dereference may read more bytes than remain in the input buffer "
            "(e.g., size < sizeof(dereferenced type)).",
            N);
        Rpt->addRange(E->getSourceRange());
        C.emitReport(std::move(Rpt));
    }
};

extern "C" void registerInputOverreadChecker(CheckerRegistry &registry)
{
    registry.addChecker<InputOverreadChecker>(
        "fuzzer.InputOverread",
        "Detect dereference that can over-read variable-length input buffer", "");
}
