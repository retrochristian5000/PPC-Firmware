/*
 *   Creation Date: <2001/06/16 21:30:18 samuel>
 *   Time-stamp: <2003/04/04 16:32:06 samuel>
 *
 *	<init.S>
 *
 *	Asm glue for ELF images
 *
 *   Copyright (C) 2001, 2002, 2003 Samuel Rydh (samuel@ibrium.se)
 *
 *   This program is free software; you can redistribute it and/or
 *   modify it under the terms of the GNU General Public License
 *   as published by the Free Software Foundation
 *
 */

#include "autoconf.h"
#include "asm/asmdefs.h"
#include "asm/processor.h"
#include "boot-layout.h"

#ifdef CONFIG_PPC32_BE
#if defined(CONFIG_PPC_64BITSUPPORT) || defined(__powerpc64__) || !defined(CONFIG_BIG_ENDIAN)
#error "ppc32-be requires the pure 32-bit big-endian firmware configuration"
#endif
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ != __ORDER_BIG_ENDIAN__
#error "ppc32-be requires big-endian target code"
#endif
#endif

#if defined(CONFIG_PPC_64BITSUPPORT) && !defined(__powerpc64__) && !defined(__clang__)
/* The ELF32 ROM also contains handlers for 64-bit PowerPC CPUs. */
	.machine "ppc64bridge"
#endif

/************************************************************************/
/*	Macros								*/
/************************************************************************/

#define ILLEGAL_VECTOR( v )	.org __vectors + v ; vector__##v: bl trap_error ;
#define VECTOR( v, dummystr )	.org __vectors + v ; vector__##v

#ifdef CONFIG_PPC_64BITSUPPORT

/* We're trying to use the same code for the ppc32 and ppc64 handlers here.
 * On ppc32 we only save/restore the registers, C considers volatile.
 *
 * On ppc64 on the other hand, we have to save/restore all registers, because
 * all OF code is 32 bits, which only saves/restores the low 32 bits of the
 * registers it clobbers.
 */

#define EXCEPTION_PREAMBLE_TEMPLATE \
	mtsprg1	r1 ;				/* scratch */ \
	mfcr	r1 ; \
	mtsprg2	r1 ;				/* scratch */ \
	lis	r1, 0x8000 ;			/* r1=0x80000000 */ \
	add.	r1,r1,r1 ;			/* r1=r1+r1 (high 32bit !0) */ \
	beq	1f; \
	\
	mfmsr	r1 ;				/* unset MSR_SF */ \
	clrldi	r1,r1,1 ; \
	mtmsrd	r1 ; \
1: \
	mfsprg0	r1 ;				/* exception stack in sprg0 */ \
.if ULONG_SIZE == 8 ; \
	addi	r1,r1,-(40 * ULONG_SIZE) ;	/* push exception frame */ \
.else ; \
	addi	r1,r1,-(20 * ULONG_SIZE) ;	/* push exception frame */ \
.endif ; \
 \
	stl	r0,(0 * ULONG_SIZE)(r1) ;	/* save r0 */ \
	mfsprg1	r0 ; \
	stl	r0,(1 * ULONG_SIZE)(r1) ;	/* save r1 */ \
	stl	r2,(2 * ULONG_SIZE)(r1) ;	/* save r2 */ \
	stl	r3,(3 * ULONG_SIZE)(r1) ;	/* save r3 */ \
	stl	r4,(4 * ULONG_SIZE)(r1) ; \
	stl	r5,(5 * ULONG_SIZE)(r1) ; \
	stl	r6,(6 * ULONG_SIZE)(r1) ; \
	stl	r7,(7 * ULONG_SIZE)(r1) ; \
	stl	r8,(8 * ULONG_SIZE)(r1) ; \
	stl	r9,(9 * ULONG_SIZE)(r1) ; \
	stl	r10,(10 * ULONG_SIZE)(r1) ; \
	stl	r11,(11 * ULONG_SIZE)(r1) ; \
	stl	r12,(12 * ULONG_SIZE)(r1) ; \
.if ULONG_SIZE == 8 ; \
	stl	r13,(17 * ULONG_SIZE)(r1) ; \
	stl	r14,(18 * ULONG_SIZE)(r1) ; \
	stl	r15,(19 * ULONG_SIZE)(r1) ; \
	stl	r16,(20 * ULONG_SIZE)(r1) ; \
	stl	r17,(21 * ULONG_SIZE)(r1) ; \
	stl	r18,(22 * ULONG_SIZE)(r1) ; \
	stl	r19,(23 * ULONG_SIZE)(r1) ; \
	stl	r20,(24 * ULONG_SIZE)(r1) ; \
	stl	r21,(25 * ULONG_SIZE)(r1) ; \
	stl	r22,(26 * ULONG_SIZE)(r1) ; \
	stl	r23,(27 * ULONG_SIZE)(r1) ; \
	stl	r24,(28 * ULONG_SIZE)(r1) ; \
	stl	r25,(29 * ULONG_SIZE)(r1) ; \
	stl	r26,(30 * ULONG_SIZE)(r1) ; \
	stl	r27,(31 * ULONG_SIZE)(r1) ; \
	stl	r28,(32 * ULONG_SIZE)(r1) ; \
	stl	r29,(33 * ULONG_SIZE)(r1) ; \
	stl	r30,(34 * ULONG_SIZE)(r1) ; \
	stl	r31,(35 * ULONG_SIZE)(r1) ; \
.endif ; \
 \
	mflr	r0 ; \
	stl	r0,(13 * ULONG_SIZE)(r1) ; \
	mfsprg2	r0 ; \
	stl	r0,(14 * ULONG_SIZE)(r1) ; \
	mfctr	r0 ; \
	stl	r0,(15 * ULONG_SIZE)(r1) ; \
	mfxer	r0 ; \
	stl	r0,(16 * ULONG_SIZE)(r1) ; \
 \
	/* 76(r1) unused */ \
	addi	r1,r1,-16 ;	/* C ABI uses 0(r1) and 4(r1)... */

#define EXCEPTION_EPILOGUE_TEMPLATE \
	addi	r1,r1,16 ;			/* pop ABI frame */ \
\
	ll	r0,(13 * ULONG_SIZE)(r1) ; \
	mtlr	r0 ; \
	ll	r0,(14 * ULONG_SIZE)(r1) ; \
	mtcr	r0 ; \
	ll	r0,(15 * ULONG_SIZE)(r1) ; \
	mtctr	r0 ; \
	ll	r0,(16 * ULONG_SIZE)(r1) ; \
	mtxer	r0 ; \
\
	ll	r0,(0 * ULONG_SIZE)(r1) ; \
	ll	r2,(2 * ULONG_SIZE)(r1) ; \
	ll	r3,(3 * ULONG_SIZE)(r1) ; \
	ll	r4,(4 * ULONG_SIZE)(r1) ; \
	ll	r5,(5 * ULONG_SIZE)(r1) ; \
	ll	r6,(6 * ULONG_SIZE)(r1) ; \
	ll	r7,(7 * ULONG_SIZE)(r1) ; \
	ll	r8,(8 * ULONG_SIZE)(r1) ; \
	ll	r9,(9 * ULONG_SIZE)(r1) ; \
	ll	r10,(10 * ULONG_SIZE)(r1) ; \
	ll	r11,(11 * ULONG_SIZE)(r1) ; \
	ll	r12,(12 * ULONG_SIZE)(r1) ; \
.if ULONG_SIZE == 8 ; \
	ll	r13,(17 * ULONG_SIZE)(r1) ; \
	ll	r14,(18 * ULONG_SIZE)(r1) ; \
	ll	r15,(19 * ULONG_SIZE)(r1) ; \
	ll	r16,(20 * ULONG_SIZE)(r1) ; \
	ll	r17,(21 * ULONG_SIZE)(r1) ; \
	ll	r18,(22 * ULONG_SIZE)(r1) ; \
	ll	r19,(23 * ULONG_SIZE)(r1) ; \
	ll	r20,(24 * ULONG_SIZE)(r1) ; \
	ll	r21,(25 * ULONG_SIZE)(r1) ; \
	ll	r22,(26 * ULONG_SIZE)(r1) ; \
	ll	r23,(27 * ULONG_SIZE)(r1) ; \
	ll	r24,(28 * ULONG_SIZE)(r1) ; \
	ll	r25,(29 * ULONG_SIZE)(r1) ; \
	ll	r26,(30 * ULONG_SIZE)(r1) ; \
	ll	r27,(31 * ULONG_SIZE)(r1) ; \
	ll	r28,(32 * ULONG_SIZE)(r1) ; \
	ll	r29,(33 * ULONG_SIZE)(r1) ; \
	ll	r30,(34 * ULONG_SIZE)(r1) ; \
	ll	r31,(35 * ULONG_SIZE)(r1) ; \
.endif ; \
	ll	r1,(1 * ULONG_SIZE)(r1) ;	/* restore stack at last */ \
	rfi

// PPC32

#define ULONG_SIZE		4
#define stl			stw
#define ll			lwz

.macro EXCEPTION_PREAMBLE
	EXCEPTION_PREAMBLE_TEMPLATE
.endm

.macro EXCEPTION_EPILOGUE
	EXCEPTION_EPILOGUE_TEMPLATE
.endm

#undef ULONG_SIZE
#undef stl
#undef ll

// PPC64

#define ULONG_SIZE		8
#define stl			std
#define ll			ld

.macro EXCEPTION_PREAMBLE_64
	EXCEPTION_PREAMBLE_TEMPLATE
.endm

.macro EXCEPTION_EPILOGUE_64
	EXCEPTION_EPILOGUE_TEMPLATE
.endm

#undef ULONG_SIZE
#undef stl
#undef ll

#define ULONG_SIZE 4
#define STACKFRAME_MINSIZE 16

#else /* !CONFIG_PPC_64BITSUPPORT */

#ifdef __powerpc64__

#define ULONG_SIZE 8
#define STACKFRAME_MINSIZE 48
#define stl std
#define ll  ld

#else

#define ULONG_SIZE 4
#define STACKFRAME_MINSIZE 16
#define stl stw
#define ll  lwz

#endif

.macro EXCEPTION_PREAMBLE
    mtsprg1 r1 /* scratch */
    mfsprg0 r1 /* exception stack in sprg0 */
    addi    r1, r1, -(20 * ULONG_SIZE) /* push exception frame */

    stl     r0,  ( 0 * ULONG_SIZE)(r1) /* save r0 */
    mfsprg1 r0
    stl     r0,  ( 1 * ULONG_SIZE)(r1) /* save r1 */
    stl     r2,  ( 2 * ULONG_SIZE)(r1) /* save r2 */
    stl     r3,  ( 3 * ULONG_SIZE)(r1) /* save r3 */
    stl     r4,  ( 4 * ULONG_SIZE)(r1)
    stl     r5,  ( 5 * ULONG_SIZE)(r1)
    stl     r6,  ( 6 * ULONG_SIZE)(r1)
    stl     r7,  ( 7 * ULONG_SIZE)(r1)
    stl     r8,  ( 8 * ULONG_SIZE)(r1)
    stl     r9,  ( 9 * ULONG_SIZE)(r1)
    stl     r10, (10 * ULONG_SIZE)(r1)
    stl     r11, (11 * ULONG_SIZE)(r1)
    stl     r12, (12 * ULONG_SIZE)(r1)

    mflr    r0
    stl     r0,  (13 * ULONG_SIZE)(r1)
    mfcr    r0
    stl     r0,  (14 * ULONG_SIZE)(r1)
    mfctr   r0
    stl     r0,  (15 * ULONG_SIZE)(r1)
    mfxer   r0
    stl     r0,  (16 * ULONG_SIZE)(r1)

    addi r1, r1, -STACKFRAME_MINSIZE /* C ABI saves LR and SP */
.endm

.macro EXCEPTION_EPILOGUE
    addi r1, r1,  STACKFRAME_MINSIZE /* pop ABI frame */

    ll    r0,  (13 * ULONG_SIZE)(r1)
    mtlr  r0
    ll    r0,  (14 * ULONG_SIZE)(r1)
    mtcr  r0
    ll    r0,  (15 * ULONG_SIZE)(r1)
    mtctr r0
    ll    r0,  (16 * ULONG_SIZE)(r1)
    mtxer r0

    ll    r0,  ( 0 * ULONG_SIZE)(r1)
    ll    r2,  ( 2 * ULONG_SIZE)(r1)
    ll    r3,  ( 3 * ULONG_SIZE)(r1)
    ll    r4,  ( 4 * ULONG_SIZE)(r1)
    ll    r5,  ( 5 * ULONG_SIZE)(r1)
    ll    r6,  ( 6 * ULONG_SIZE)(r1)
    ll    r7,  ( 7 * ULONG_SIZE)(r1)
    ll    r8,  ( 8 * ULONG_SIZE)(r1)
    ll    r9,  ( 9 * ULONG_SIZE)(r1)
    ll    r10, (10 * ULONG_SIZE)(r1)
    ll    r11, (11 * ULONG_SIZE)(r1)
    ll    r12, (12 * ULONG_SIZE)(r1)

    ll    r1,  ( 1 * ULONG_SIZE)(r1) /* restore stack at last */
    RFI
.endm

#endif /* !CONFIG_PPC_64BITSUPPORT */

/************************************************************************/
/*	vectors								*/
/************************************************************************/

        .section .text.vectors, "ax"
GLOBL(__vectors):
	nop			// NULL-jmp trap
1:	nop			//
	b	1b

VECTOR( 0x100, "SRE" ):
GLOBL(__reset_vector):
#ifdef CONFIG_PPC32_BE
GLOBL(__openbios_ppc32_be):
#endif
        b       _entry

trap_error:
#if defined(CONFIG_PPC_64BITSUPPORT) || defined(__powerpc64__)
	lis	r1, 0x8000			/* r1=0x80000000 */
	add.	r1,r1,r1			/* r1=r1+r1 (high 32bit !0) */
	beq	1f

	mfmsr	r1  				/* unset MSR_SF */
	clrldi	r1,r1,1
	mtmsrd	r1
	isync
1:
#endif
	mflr	r3
	LOAD_REG_FUNC(r4, unexpected_excep)
	mtctr r4
	bctr

ILLEGAL_VECTOR( 0x200 )

VECTOR( 0x300, "DSI" ):
	b	real_dsi

ILLEGAL_VECTOR( 0x380 )

VECTOR( 0x400, "ISI" ):
	b	real_isi

ILLEGAL_VECTOR( 0x480 )

	ILLEGAL_VECTOR( 0x500 )
	ILLEGAL_VECTOR( 0x600 )
	ILLEGAL_VECTOR( 0x700 )

VECTOR( 0x800, "FPU" ):
	mtsprg1	r3
	mfsrr1	r3
	ori	r3,r3,0x2000
	mtsrr1	r3
	mfsprg1	r3
	RFI

ILLEGAL_VECTOR( 0x900 )
ILLEGAL_VECTOR( 0xa00 )
ILLEGAL_VECTOR( 0xb00 )
ILLEGAL_VECTOR( 0xc00 )
ILLEGAL_VECTOR( 0xd00 )
ILLEGAL_VECTOR( 0xe00 )
ILLEGAL_VECTOR( 0xf00 )
ILLEGAL_VECTOR( 0xf20 )
ILLEGAL_VECTOR( 0x1000 )
ILLEGAL_VECTOR( 0x1100 )
ILLEGAL_VECTOR( 0x1200 )
ILLEGAL_VECTOR( 0x1300 )
ILLEGAL_VECTOR( 0x1400 )
ILLEGAL_VECTOR( 0x1500 )
ILLEGAL_VECTOR( 0x1600 )
ILLEGAL_VECTOR( 0x1700 )

#ifdef CONFIG_PPC_64BITSUPPORT

VECTOR( 0x2000, "DSI_64" ):
	EXCEPTION_PREAMBLE_64
	LOAD_REG_IMMEDIATE(r3, dsi_exception)
	mtctr	r3
	bctrl
	EXCEPTION_EPILOGUE_64

VECTOR( 0x2200, "ISI_64" ):
	EXCEPTION_PREAMBLE_64
	LOAD_REG_IMMEDIATE(r3, isi_exception)
	mtctr	r3
	bctrl
	EXCEPTION_EPILOGUE_64

#endif

real_dsi:
	EXCEPTION_PREAMBLE
	LOAD_REG_FUNC(r3, dsi_exception)
	mtctr	r3
	bctrl
	b exception_return

real_isi:
	EXCEPTION_PREAMBLE
	LOAD_REG_FUNC(r3, isi_exception)
	mtctr	r3
	bctrl
	b exception_return

exception_return:
	EXCEPTION_EPILOGUE

GLOBL(__vectors_end):

/************************************************************************/
/*	entry								*/
/************************************************************************/

GLOBL(_entry):

#ifdef CONFIG_PPC_64BITSUPPORT
	li	r0,0

	lis	r3, 0x8000			/* r1=0x80000000 */
	add.	r3,r3,r3			/* r1=r1+r1 (high 32bit !0) */
	beq	no_64bit			/* only true when !MSR_SF */

	/* clear MSR, disable MMU, SF */
	mtmsrd	r0
	b	real_entry

no_64bit:
	/* clear MSR, disable MMU */
	mtmsr	r0

real_entry:
	isync
#elif defined(CONFIG_PPC32_BE)
	/* Reject unsupported PVRs before touching RAM or setting up a PPC32 MMU.
	 * Keep this list in sync with the 32-bit entries of ppc_defs[]. */
	mfspr	r3,287
	srwi	r3,r3,16
	cmplwi	r3,0x0004
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x0009
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x000a
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x0008
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x1008
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x7000
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x7002
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x000c
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x800c
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x8000
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x8001
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x8002
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x8003
	beq	.Lstrict_cpu_ok
	cmplwi	r3,0x8004
	beq	.Lstrict_cpu_ok
GLOBL(early_boot_bad_cpu):
	b	early_boot_bad_cpu
.Lstrict_cpu_ok:
	/* The dedicated PPC32 ROM never executes a 64-bit MSR operation. */
	li	r0,0
	mtmsr	r0
	isync
#endif

	/* Validate fw_cfg before touching guest RAM or constructing a stack. */
	bl compute_ramsize
	mr r11,r3

	/* copy exception vectors */

	LOAD_REG_IMMEDIATE(r3, __vectors)
	li	r4,0
	li	r5,__vectors_end - __vectors + 15
	rlwinm	r5,r5,0,0,28
1:	lwz	r6,0(r3)
	lwz	r7,4(r3)
	lwz	r8,8(r3)
	lwz	r9,12(r3)
	stw	r6,0(r4)
	stw	r7,4(r4)
	stw	r8,8(r4)
	stw	r9,12(r4)
	addi	r5,r5,-16
	addi	r3,r3,16
	addi	r4,r4,16
	cmpwi	r5,0
	bgt	1b

	/* Publish the copied vectors before invalidating instruction blocks. */
	li	r3,0
2:	dcbst	0,r3
	addi	r3,r3,32
	cmplw	r3,r4
	blt	2b
	sync
	li	r3,0
3:	icbi	0,r3
	addi	r3,r3,32
	cmplw	r3,r4
	blt	3b
	sync
	isync

	mr r3,r11

	/* Memory map:
	 *
	 * Top +-------------------------+
	 *     |                         |
	 *     | ROM into RAM (1 MB)     |
	 *     |                         |
	 *     +-------------------------+
	 *     |                         |
	 *     | MMU Hash Table          |
	 *     |                         |
	 *     +-------------------------+
	 *     |                         |
	 *     | Exception Stack (32 kB) |
	 *     |                         |
	 *     +-------------------------+
	 *     |                         |
	 *     | Stack (64 kB)           |
	 *     |                         |
	 *     +-------------------------+
	 *     |                         |
	 *     | Client Stack (64 kB)    |
	 *     |                         |
	 *     +-------------------------+
	 *     |                         |
	 *     | Malloc Zone (1.5 MiB)   |
	 *     |                         |
	 *     +-------------------------+
	 *     :                         :
	 * Bottom
	 */

	/* Match setup_mmu() exactly, including the larger 64-bit hash table. */
	addis r1,r3,-(BOOT_ROM_SIZE >> 16)
	addis r1,r1,-BOOT_HASH_RESERVE_HI
	clrrwi r1,r1,20

	/* setup exception stack */

	mtsprg0	r1

	/* setup stack */

	addi r1,r1,-BOOT_EXCEPTION_STACK_SIZE
	/* Establish an aligned ABI linkage area before calling C. */
	addi r1,r1,-STACKFRAME_MINSIZE
	li r0,0
	PPC_STL r0,0(r1)

#ifdef __powerpc64__
	/* set up TOC pointer */

	LOAD_REG_IMMEDIATE(r2, setup_mmu)
	ld r2, 8(r2)
#endif

	bl	BRANCH_LABEL(setup_mmu)

	/* load stack pointer into context */
	LOAD_REG_IMMEDIATE(r4, __context)
	PPC_LL  r4, 0(r4)
	PPC_STL r1, BOOT_CONTEXT_SP_OFFSET(r4)

	bl	BRANCH_LABEL(__switch_context_nosave)
1:	nop
	b	1b

        .data
        .balign 8
GLOBL(saved_stack):
        DATA_LONG(0)
        
        .previous

#ifdef __powerpc64__
#define STKOFF STACKFRAME_MINSIZE
#define SAVE_SPACE 352 /* 344-byte save area, aligned */
#define CALLBACK_LINKAGE_SIZE 112
#else
#define STKOFF 8
#define SAVE_SPACE 160 /* 156-byte save area, aligned */
#define CALLBACK_LINKAGE_SIZE 16
#endif

GLOBL(of_client_callback):
#ifdef CONFIG_PPC64
	PPC_STLU r1, -(STACKFRAME_MINSIZE + 16)(r1)
#else
	PPC_STLU r1, -STACKFRAME_MINSIZE(r1) /* fits within alignment */
#endif

	/* save r4 */
	PPC_STL r4, STKOFF(r1)
	
	/* save lr */
	mflr	r4
	PPC_STL r4, PPC_LR_STKOFF(r1)
	
	/* restore OF stack */
	LOAD_REG_IMMEDIATE(r4, saved_stack)
	PPC_LL  r4, 0(r4)
#ifdef __powerpc64__
	cmpdi	r4,0
#else
	cmpwi	r4,0
#endif
	beq	.Lcallback_no_stack

	/* The firmware stack must satisfy the C ABI at the call below. */
	PPC_STLU r4, -SAVE_SPACE(r4)
	PPC_STL  r1, (STKOFF)(r4)	// save caller stack
	mr	r1,r4
	
	PPC_STL  r3,  (STKOFF + 5 * ULONG_SIZE)(r1)
	PPC_STL  r2,  (STKOFF + 4 * ULONG_SIZE)(r1)
	PPC_STL  r0,  (STKOFF + 3 * ULONG_SIZE)(r1)
	
	/* save ctr, cr and xer */
	mfctr	r2
	PPC_STL  r2,  (STKOFF + 6 * ULONG_SIZE)(r1)
	mfcr	r2
	PPC_STL  r2,  (STKOFF + 7 * ULONG_SIZE)(r1)
	mfxer	r2
	PPC_STL  r2,  (STKOFF + 8 * ULONG_SIZE)(r1)
	
	/* save r5 - r31 */
	PPC_STL  r5,  (STKOFF + 10 * ULONG_SIZE)(r1)
	PPC_STL  r6,  (STKOFF + 11 * ULONG_SIZE)(r1)
	PPC_STL  r7,  (STKOFF + 12 * ULONG_SIZE)(r1)
	PPC_STL  r8,  (STKOFF + 13 * ULONG_SIZE)(r1)
	PPC_STL  r9,  (STKOFF + 14 * ULONG_SIZE)(r1)
	PPC_STL  r10,  (STKOFF + 15 * ULONG_SIZE)(r1)
	PPC_STL  r11,  (STKOFF + 16 * ULONG_SIZE)(r1)
	PPC_STL  r12,  (STKOFF + 17 * ULONG_SIZE)(r1)
	PPC_STL  r13,  (STKOFF + 18 * ULONG_SIZE)(r1)
	PPC_STL  r14,  (STKOFF + 19 * ULONG_SIZE)(r1)
	PPC_STL  r15,  (STKOFF + 20 * ULONG_SIZE)(r1)
	PPC_STL  r16,  (STKOFF + 21 * ULONG_SIZE)(r1)
	PPC_STL  r17,  (STKOFF + 22 * ULONG_SIZE)(r1)
	PPC_STL  r18,  (STKOFF + 23 * ULONG_SIZE)(r1)
	PPC_STL  r19,  (STKOFF + 24 * ULONG_SIZE)(r1)
	PPC_STL  r20,  (STKOFF + 25 * ULONG_SIZE)(r1)
	PPC_STL  r21,  (STKOFF + 26 * ULONG_SIZE)(r1)
	PPC_STL  r22,  (STKOFF + 27 * ULONG_SIZE)(r1)
	PPC_STL  r23,  (STKOFF + 28 * ULONG_SIZE)(r1)
	PPC_STL  r24,  (STKOFF + 29 * ULONG_SIZE)(r1)
	PPC_STL  r25,  (STKOFF + 30 * ULONG_SIZE)(r1)
	PPC_STL  r26,  (STKOFF + 31 * ULONG_SIZE)(r1)
	PPC_STL  r27,  (STKOFF + 32 * ULONG_SIZE)(r1)
	PPC_STL  r28,  (STKOFF + 33 * ULONG_SIZE)(r1)
	PPC_STL  r29,  (STKOFF + 34 * ULONG_SIZE)(r1)
	PPC_STL  r30,  (STKOFF + 35 * ULONG_SIZE)(r1)
	PPC_STL  r31,  (STKOFF + 36 * ULONG_SIZE)(r1)
	
#ifdef CONFIG_PPC64
	LOAD_REG_IMMEDIATE(r2, of_client_interface)
	ld  r2, 8(r2)
#endif
	
	/* Keep the C callee linkage/parameter area outside the register image. */
	PPC_STLU r1, -CALLBACK_LINKAGE_SIZE(r1)
	bl	BRANCH_LABEL(of_client_interface)
	addi	r1,r1,CALLBACK_LINKAGE_SIZE
	
	/* restore r5 - r31 */
	PPC_LL  r5,  (STKOFF + 10 * ULONG_SIZE)(r1)
	PPC_LL  r6,  (STKOFF + 11 * ULONG_SIZE)(r1)
	PPC_LL  r7,  (STKOFF + 12 * ULONG_SIZE)(r1)
	PPC_LL  r8,  (STKOFF + 13 * ULONG_SIZE)(r1)
	PPC_LL  r9,  (STKOFF + 14 * ULONG_SIZE)(r1)
	PPC_LL  r10,  (STKOFF + 15 * ULONG_SIZE)(r1)
	PPC_LL  r11,  (STKOFF + 16 * ULONG_SIZE)(r1)
	PPC_LL  r12,  (STKOFF + 17 * ULONG_SIZE)(r1)
	PPC_LL  r13,  (STKOFF + 18 * ULONG_SIZE)(r1)
	PPC_LL  r14,  (STKOFF + 19 * ULONG_SIZE)(r1)
	PPC_LL  r15,  (STKOFF + 20 * ULONG_SIZE)(r1)
	PPC_LL  r16,  (STKOFF + 21 * ULONG_SIZE)(r1)
	PPC_LL  r17,  (STKOFF + 22 * ULONG_SIZE)(r1)
	PPC_LL  r18,  (STKOFF + 23 * ULONG_SIZE)(r1)
	PPC_LL  r19,  (STKOFF + 24 * ULONG_SIZE)(r1)
	PPC_LL  r20,  (STKOFF + 25 * ULONG_SIZE)(r1)
	PPC_LL  r21,  (STKOFF + 26 * ULONG_SIZE)(r1)
	PPC_LL  r22,  (STKOFF + 27 * ULONG_SIZE)(r1)
	PPC_LL  r23,  (STKOFF + 28 * ULONG_SIZE)(r1)
	PPC_LL  r24,  (STKOFF + 29 * ULONG_SIZE)(r1)
	PPC_LL  r25,  (STKOFF + 30 * ULONG_SIZE)(r1)
	PPC_LL  r26,  (STKOFF + 31 * ULONG_SIZE)(r1)
	PPC_LL  r27,  (STKOFF + 32 * ULONG_SIZE)(r1)
	PPC_LL  r28,  (STKOFF + 33 * ULONG_SIZE)(r1)
	PPC_LL  r29,  (STKOFF + 34 * ULONG_SIZE)(r1)
	PPC_LL  r30,  (STKOFF + 35 * ULONG_SIZE)(r1)
	PPC_LL  r31,  (STKOFF + 36 * ULONG_SIZE)(r1)
	
	/* restore ctr, cr and xer */
	PPC_LL r2,  (STKOFF + 6 * ULONG_SIZE)(r1)
	mtctr	r2
	PPC_LL r2,  (STKOFF + 7 * ULONG_SIZE)(r1)
	mtcr	r2
	PPC_LL r2,  (STKOFF + 8 * ULONG_SIZE)(r1)
	mtxer	r2
	
	/* restore r0 and r2 */
	PPC_LL r2,  (STKOFF + 4 * ULONG_SIZE)(r1)
	PPC_LL r0,  (STKOFF + 3 * ULONG_SIZE)(r1)
	
	/* restore caller stack */
	PPC_LL  r1,  (STKOFF)(r1)
	b	.Lcallback_return

.Lcallback_no_stack:
	li	r3,-1			/* CIF transport failure */

.Lcallback_return:
	PPC_LL  r4, PPC_LR_STKOFF(r1)
	mtlr	r4
	PPC_LL  r4, STKOFF(r1)
	PPC_LL  r1, 0(r1)
	
	blr

	/* rtas glue (must be reloctable) */
GLOBL(of_rtas_start):
	/* r3 = argument buffer, r4 = of_rtas_start */
	/* according to the CHRP standard, cr must be preserved (cr0/cr1 too?) */
	blr
GLOBL(of_rtas_end):


#define CACHE_LINE_SIZE         32
#define LG_CACHE_LINE_SIZE      5

/* flush_icache_range( unsigned long start, unsigned long stop) */
_GLOBAL(flush_icache_range):
        /* Half-open range [start, stop); do not round an empty range. */
#ifdef __powerpc64__
        cmpld   r4,r3
#else
        cmplw   r4,r3
#endif
        blelr
        li      r5,CACHE_LINE_SIZE-1
        andc    r3,r3,r5
        addi    r4,r4,-1
        andc    r4,r4,r5
        subf    r4,r3,r4
#ifdef __powerpc64__
        srdi    r4,r4,LG_CACHE_LINE_SIZE
#else
        srwi    r4,r4,LG_CACHE_LINE_SIZE
#endif
        addi    r4,r4,1
        mtctr   r4
        mr      r6,r3
1:      dcbst   0,r3
        addi    r3,r3,CACHE_LINE_SIZE
        bdnz    1b
        sync                            /* wait for dcbst's to get to ram */
        mtctr   r4
2:      icbi    0,r6
        addi    r6,r6,CACHE_LINE_SIZE
        bdnz    2b
        sync                            /* additional sync needed on g4 */
        isync
        blr

/* flush_dcache_range( unsigned long start, unsigned long stop) */
_GLOBAL(flush_dcache_range):
        /* Half-open range [start, stop); do not round an empty range. */
#ifdef __powerpc64__
        cmpld   r4,r3
#else
        cmplw   r4,r3
#endif
        blelr
        li      r5,CACHE_LINE_SIZE-1
        andc    r3,r3,r5
        addi    r4,r4,-1
        andc    r4,r4,r5
        subf    r4,r3,r4
#ifdef __powerpc64__
        srdi    r4,r4,LG_CACHE_LINE_SIZE
#else
        srwi    r4,r4,LG_CACHE_LINE_SIZE
#endif
        addi    r4,r4,1
        mtctr   r4
        mr      r6,r3
1:      dcbst   0,r3
        addi    r3,r3,CACHE_LINE_SIZE
        bdnz    1b
        sync                            /* wait for dcbst's to get to ram */
        mtctr   r4
2:      dcbi    0,r6
        addi    r6,r6,CACHE_LINE_SIZE
        bdnz    2b
        sync
        blr

        /* Get RAM size from QEMU configuration device */

#define CFG_ADDR 0xf0000510
#define FW_CFG_SIGNATURE        0x00
#define FW_CFG_RAM_SIZE         0x03

compute_ramsize:
        LOAD_REG_IMMEDIATE(r9, CFG_ADDR)
        li      r0,FW_CFG_SIGNATURE
        sth     r0,0(r9)
        lbz     r0,2(r9)
        cmpwi   r0,0x51         /* Q */
        bne     early_boot_bad_fw_cfg
        lbz     r0,2(r9)
        cmpwi   r0,0x45         /* E */
        bne     early_boot_bad_fw_cfg
        lbz     r0,2(r9)
        cmpwi   r0,0x4d         /* M */
        bne     early_boot_bad_fw_cfg
        lbz     r0,2(r9)
        cmpwi   r0,0x55         /* U */
        bne     early_boot_bad_fw_cfg
        li      r0,FW_CFG_RAM_SIZE
        sth     r0,0(r9)
        LOAD_REG_IMMEDIATE(r9, CFG_ADDR + 2)
        lbz     r1,0(r9)
        lbz     r0,0(r9)
        slwi    r0,r0,8
        or      r1,r1,r0
        lbz     r0,0(r9)
        slwi    r0,r0,16
        or      r1,r1,r0
        lbz     r0,0(r9)
        slwi    r0,r0,24
        or      r3,r1,r0
        /* fw_cfg integers are little endian; consume all eight bytes. */
        lbz     r10,0(r9)
        lbz     r0,0(r9)
        or      r10,r10,r0
        lbz     r0,0(r9)
        or      r10,r10,r0
        lbz     r0,0(r9)
        or.     r10,r10,r0
        bne     early_boot_bad_ram
        lis     r0,(BOOT_MIN_RAM >> 16)
        cmplw   r3,r0
        blt     early_boot_bad_ram
        andi.   r0,r3,(BOOT_PAGE_SIZE - 1)
        bne     early_boot_bad_ram
        blr

/* No C stack or console is available yet. Keep distinct debugger PCs. */
GLOBL(early_boot_bad_fw_cfg):
        b       early_boot_bad_fw_cfg
GLOBL(early_boot_bad_ram):
        b       early_boot_bad_ram

        /* Hard reset vector */
	.section .romentry,"ax"
	bl	_entry
